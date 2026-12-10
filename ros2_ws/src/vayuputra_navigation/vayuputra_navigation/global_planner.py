import heapq
import math
from typing import List, Optional, Tuple

import numpy as np
from scipy.ndimage import distance_transform_edt


class AStarPlanner:
    """Grid-based A* global path planner with clearance inflation on OccupancyGrid."""

    def __init__(
        self,
        occupied_threshold: int = 50,
        robot_radius: float = 0.28,
        soft_clearance_radius: float = 0.55,
        unknown_cost: float = 1.4,
        virtual_margin_m: float = 4.0,
        max_waypoint_spacing: float = 1.2,
        downsample_factor: int = 2,
    ):
        self.occupied_threshold = int(occupied_threshold)
        self.robot_radius = float(robot_radius)
        self.soft_clearance_radius = max(float(soft_clearance_radius), self.robot_radius + 0.05)
        self.unknown_cost = float(unknown_cost)
        self.virtual_margin_m = float(virtual_margin_m)
        self.max_waypoint_spacing = float(max_waypoint_spacing)
        self.downsample_factor = max(1, int(downsample_factor))

        # Latest cached distance/grid metadata for path validity checks
        self._last_origin_x = 0.0
        self._last_origin_y = 0.0
        self._last_resolution = 0.05
        self._last_blocked: Optional[np.ndarray] = None
        self._last_dist_m: Optional[np.ndarray] = None

    def _build_grid(
        self,
        occupancy_msg,
        points_xy: List[Tuple[float, float]],
    ) -> Tuple[np.ndarray, float, float, float]:
        res = float(occupancy_msg.info.resolution)
        if res <= 0.0:
            raise ValueError(f'Invalid map resolution: {res}')

        map_w = int(occupancy_msg.info.width)
        map_h = int(occupancy_msg.info.height)
        map_ox = float(occupancy_msg.info.origin.position.x)
        map_oy = float(occupancy_msg.info.origin.position.y)
        map_max_x = map_ox + map_w * res
        map_max_y = map_oy + map_h * res

        xs = [p[0] for p in points_xy] + [map_ox, map_max_x]
        ys = [p[1] for p in points_xy] + [map_oy, map_max_y]

        min_x = min(xs) - (self.virtual_margin_m if min(xs) < map_ox else 0.0)
        min_y = min(ys) - (self.virtual_margin_m if min(ys) < map_oy else 0.0)
        max_x = max(xs) + (self.virtual_margin_m if max(xs) > map_max_x else 0.0)
        max_y = max(ys) + (self.virtual_margin_m if max(ys) > map_max_y else 0.0)

        # Align origin to map_ox, map_oy grid steps to avoid sub-cell shift
        col_shift = int(math.floor((min_x - map_ox) / res))
        row_shift = int(math.floor((min_y - map_oy) / res))
        ox = map_ox + col_shift * res
        oy = map_oy + row_shift * res

        width = max(int(math.ceil((max_x - ox) / res)), 1)
        height = max(int(math.ceil((max_y - oy) / res)), 1)

        grid = np.full((height, width), -1, dtype=np.int16)

        if map_w > 0 and map_h > 0 and len(occupancy_msg.data) == map_w * map_h:
            src = np.asarray(occupancy_msg.data, dtype=np.int16).reshape((map_h, map_w))
            r0 = -row_shift
            c0 = -col_shift
            grid[r0:r0 + map_h, c0:c0 + map_w] = src

        f = self.downsample_factor
        if f > 1:
            pad_h = (-height) % f
            pad_w = (-width) % f
            if pad_h or pad_w:
                grid = np.pad(grid, ((0, pad_h), (0, pad_w)), mode='constant', constant_values=-1)
            nh = grid.shape[0] // f
            nw = grid.shape[1] // f
            blocks = grid.reshape(nh, f, nw, f)
            # Conservative downsampling: occupied if any sub-cell is occupied; free if any is free and none occupied
            has_occ = np.any(blocks >= self.occupied_threshold, axis=(1, 3))
            has_free = np.any((blocks >= 0) & (blocks < self.occupied_threshold), axis=(1, 3))
            ds = np.full((nh, nw), -1, dtype=np.int16)
            ds[has_free] = 0
            ds[has_occ] = 100
            grid = ds
            res = res * f

        return grid, ox, oy, res

    def _compute_clearance(
        self,
        grid: np.ndarray,
        res: float,
    ) -> Tuple[np.ndarray, np.ndarray]:
        occupied = grid >= self.occupied_threshold
        if np.any(occupied):
            dist_m = distance_transform_edt(~occupied) * res
        else:
            dist_m = np.full(grid.shape, 1e6, dtype=np.float64)
        blocked = dist_m <= self.robot_radius
        return blocked, dist_m

    @staticmethod
    def _world_to_cell(x: float, y: float, ox: float, oy: float, res: float) -> Tuple[int, int]:
        c = int(math.floor((x - ox) / res))
        r = int(math.floor((y - oy) / res))
        return r, c

    @staticmethod
    def _cell_to_world(r: int, c: int, ox: float, oy: float, res: float) -> Tuple[float, float]:
        return ox + (c + 0.5) * res, oy + (r + 0.5) * res

    @staticmethod
    def _nearest_free_cell(
        r: int,
        c: int,
        blocked: np.ndarray,
        dist_m: np.ndarray,
        max_radius_cells: int,
    ) -> Optional[Tuple[int, int]]:
        h, w = blocked.shape
        r = max(0, min(h - 1, r))
        c = max(0, min(w - 1, c))
        if not blocked[r, c]:
            return r, c

        best_cell = None
        best_score = float('inf')
        r_min = max(0, r - max_radius_cells)
        r_max = min(h - 1, r + max_radius_cells)
        c_min = max(0, c - max_radius_cells)
        c_max = min(w - 1, c + max_radius_cells)

        for nr in range(r_min, r_max + 1):
            for nc in range(c_min, c_max + 1):
                if blocked[nr, nc]:
                    continue
                d2 = (nr - r) ** 2 + (nc - c) ** 2
                if d2 <= max_radius_cells ** 2:
                    # Prefer closest free cell, breaking ties toward higher obstacle clearance
                    score = d2 - 0.1 * float(dist_m[nr, nc])
                    if score < best_score:
                        best_score = score
                        best_cell = (nr, nc)
        return best_cell

    def is_path_blocked(
        self,
        occupancy_msg,
        waypoints_xy: List[Tuple[float, float]],
    ) -> bool:
        """Return True if any remaining waypoint segment passes through an inflated obstacle."""
        if not waypoints_xy or occupancy_msg is None:
            return False

        grid, ox, oy, res = self._build_grid(occupancy_msg, waypoints_xy)
        blocked, _ = self._compute_clearance(grid, res)
        h, w = blocked.shape

        for i in range(len(waypoints_xy) - 1):
            x0, y0 = waypoints_xy[i]
            x1, y1 = waypoints_xy[i + 1]
            seg_len = math.hypot(x1 - x0, y1 - y0)
            steps = max(int(math.ceil(seg_len / (0.5 * res))), 1)
            for s in range(steps + 1):
                t = s / steps
                x = x0 + t * (x1 - x0)
                y = y0 + t * (y1 - y0)
                r, c = self._world_to_cell(x, y, ox, oy, res)
                if 0 <= r < h and 0 <= c < w and blocked[r, c]:
                    return True
        return False

    def _segment_clear(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        ox: float,
        oy: float,
        res: float,
        blocked: np.ndarray,
        dist_m: np.ndarray,
        min_clearance: float,
    ) -> bool:
        h, w = blocked.shape
        seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        steps = max(int(math.ceil(seg_len / (0.5 * res))), 1)
        for s in range(steps + 1):
            t = s / steps
            x = p0[0] + t * (p1[0] - p0[0])
            y = p0[1] + t * (p1[1] - p0[1])
            r, c = self._world_to_cell(x, y, ox, oy, res)
            if not (0 <= r < h and 0 <= c < w):
                return False
            if blocked[r, c] or dist_m[r, c] < min_clearance:
                return False
        return True

    def _prune_and_densify(
        self,
        raw_pts: List[Tuple[float, float]],
        ox: float,
        oy: float,
        res: float,
        blocked: np.ndarray,
        dist_m: np.ndarray,
    ) -> List[Tuple[float, float]]:
        if len(raw_pts) <= 2:
            pruned = list(raw_pts)
        else:
            pruned = [raw_pts[0]]
            idx = 0
            n = len(raw_pts)
            while idx < n - 1:
                next_idx = idx + 1
                # Greedy furthest line-of-sight jump while preserving clearance
                for cand in range(n - 1, idx + 1, -1):
                    r_a, c_a = self._world_to_cell(raw_pts[idx][0], raw_pts[idx][1], ox, oy, res)
                    r_b, c_b = self._world_to_cell(raw_pts[cand][0], raw_pts[cand][1], ox, oy, res)
                    req_clear = min(
                        float(dist_m[r_a, c_a]),
                        float(dist_m[r_b, c_b]),
                        self.soft_clearance_radius * 0.85,
                    )
                    req_clear = max(req_clear, self.robot_radius + 0.05)
                    if self._segment_clear(
                        raw_pts[idx], raw_pts[cand], ox, oy, res, blocked, dist_m, req_clear
                    ):
                        next_idx = cand
                        break
                pruned.append(raw_pts[next_idx])
                idx = next_idx

        # Subdivide long segments for smooth tracking
        dense: List[Tuple[float, float]] = [pruned[0]]
        for i in range(len(pruned) - 1):
            x0, y0 = pruned[i]
            x1, y1 = pruned[i + 1]
            seg_len = math.hypot(x1 - x0, y1 - y0)
            if seg_len > self.max_waypoint_spacing:
                n_sub = int(math.ceil(seg_len / self.max_waypoint_spacing))
                for k in range(1, n_sub + 1):
                    t = k / n_sub
                    dense.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
            else:
                dense.append((x1, y1))
        return dense

    def plan(
        self,
        occupancy_msg,
        start_xy: Tuple[float, float],
        goal_xy: Tuple[float, float],
    ) -> Optional[List[Tuple[float, float]]]:
        """Compute an obstacle-free path from start_xy to goal_xy in map frame."""
        if occupancy_msg is None:
            return None

        grid, ox, oy, res = self._build_grid(occupancy_msg, [start_xy, goal_xy])
        blocked, dist_m = self._compute_clearance(grid, res)
        h, w = grid.shape

        self._last_origin_x = ox
        self._last_origin_y = oy
        self._last_resolution = res
        self._last_blocked = blocked
        self._last_dist_m = dist_m

        sr0, sc0 = self._world_to_cell(start_xy[0], start_xy[1], ox, oy, res)
        gr0, gc0 = self._world_to_cell(goal_xy[0], goal_xy[1], ox, oy, res)

        snap_cells = max(int(math.ceil(0.8 / res)), 4)
        start_cell = self._nearest_free_cell(sr0, sc0, blocked, dist_m, snap_cells)
        goal_cell = self._nearest_free_cell(gr0, gc0, blocked, dist_m, snap_cells)
        if start_cell is None or goal_cell is None:
            return None

        sr, sc = start_cell
        gr, gc = goal_cell
        if (sr, sc) == (gr, gc):
            return [start_xy, goal_xy]

        # Precompute per-cell traversal multiplier + clearance penalty
        clear_span = max(self.soft_clearance_radius - self.robot_radius, 1e-4)
        cell_cost = np.where(grid < 0, self.unknown_cost, 1.0)
        soft_mask = dist_m < self.soft_clearance_radius
        if np.any(soft_mask):
            norm_pen = np.clip((self.soft_clearance_radius - dist_m[soft_mask]) / clear_span, 0.0, 1.0)
            cell_cost[soft_mask] += 4.0 * (norm_pen ** 2)

        neighbors = [
            (-1, 0, 1.0),
            (1, 0, 1.0),
            (0, -1, 1.0),
            (0, 1, 1.0),
            (-1, -1, math.sqrt(2.0)),
            (-1, 1, math.sqrt(2.0)),
            (1, -1, math.sqrt(2.0)),
            (1, 1, math.sqrt(2.0)),
        ]

        g_score = np.full((h, w), np.inf, dtype=np.float64)
        closed = np.zeros((h, w), dtype=bool)
        parent_r = np.full((h, w), -1, dtype=np.int32)
        parent_c = np.full((h, w), -1, dtype=np.int32)

        def octile(r1: int, c1: int, r2: int, c2: int) -> float:
            dr = abs(r1 - r2)
            dc = abs(c1 - c2)
            return min(dr, dc) * math.sqrt(2.0) + abs(dr - dc)

        g_score[sr, sc] = 0.0
        open_heap: List[Tuple[float, float, int, int]] = []
        heapq.heappush(open_heap, (octile(sr, sc, gr, gc), 0.0, sr, sc))

        found = False
        while open_heap:
            _, cur_g, r, c = heapq.heappop(open_heap)
            if closed[r, c]:
                continue
            if (r, c) == (gr, gc):
                found = True
                break
            closed[r, c] = True

            for dr, dc, base_d in neighbors:
                nr = r + dr
                nc = c + dc
                if not (0 <= nr < h and 0 <= nc < w):
                    continue
                if closed[nr, nc] or blocked[nr, nc]:
                    continue
                # Prevent cutting corners diagonally past blocked cells
                if dr != 0 and dc != 0:
                    if blocked[r + dr, c] or blocked[r, c + dc]:
                        continue

                tentative_g = cur_g + base_d * float(cell_cost[nr, nc])
                if tentative_g < g_score[nr, nc]:
                    g_score[nr, nc] = tentative_g
                    parent_r[nr, nc] = r
                    parent_c[nr, nc] = c
                    f = tentative_g + octile(nr, nc, gr, gc)
                    heapq.heappush(open_heap, (f, tentative_g, nr, nc))

        if not found:
            return None

        # Reconstruct path
        cells = []
        cr, cc = gr, gc
        while cr != -1 and cc != -1:
            cells.append((cr, cc))
            if (cr, cc) == (sr, sc):
                break
            pr, pc = int(parent_r[cr, cc]), int(parent_c[cr, cc])
            cr, cc = pr, pc
        cells.reverse()

        raw_world = [self._cell_to_world(r, c, ox, oy, res) for r, c in cells]
        raw_world[0] = start_xy
        # Append exact goal if it is free; otherwise keep snapped free cell
        gr_exact, gc_exact = self._world_to_cell(goal_xy[0], goal_xy[1], ox, oy, res)
        if 0 <= gr_exact < h and 0 <= gc_exact < w and not blocked[gr_exact, gc_exact]:
            raw_world[-1] = goal_xy

        return self._prune_and_densify(raw_world, ox, oy, res, blocked, dist_m)
