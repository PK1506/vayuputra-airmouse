import math
import numpy as np
from nav_msgs.msg import OccupancyGrid

from vayuputra_navigation.global_planner import AStarPlanner


def _make_grid(width: int, height: int, res: float, ox: float, oy: float, default: int = 0):
    msg = OccupancyGrid()
    msg.info.resolution = res
    msg.info.width = width
    msg.info.height = height
    msg.info.origin.position.x = ox
    msg.info.origin.position.y = oy
    arr = np.full((height, width), default, dtype=np.int8)
    return msg, arr


def _fill_box(arr, res, ox, oy, x_min, x_max, y_min, y_max, val=100):
    c0 = max(0, int(math.floor((x_min - ox) / res)))
    c1 = min(arr.shape[1], int(math.ceil((x_max - ox) / res)))
    r0 = max(0, int(math.floor((y_min - oy) / res)))
    r1 = min(arr.shape[0], int(math.ceil((y_max - oy) / res)))
    arr[r0:r1, c0:c1] = val


def test_astar_avoids_obstacle_and_replans():
    res = 0.05
    msg, arr = _make_grid(240, 240, res, -6.0, -6.0, default=0)
    # obstacle_1 in airmouse_map: center (2, 1), size 2x2 -> [1, 3] x [0, 2]
    _fill_box(arr, res, -6.0, -6.0, 1.0, 3.0, 0.0, 2.0, 100)
    msg.data = arr.flatten().tolist()

    planner = AStarPlanner()
    path = planner.plan(msg, (0.0, 0.0), (4.5, 2.0))
    assert path is not None and len(path) >= 2
    assert math.hypot(path[-1][0] - 4.5, path[-1][1] - 2.0) < 0.1
    assert not planner.is_path_blocked(msg, path)

    # Verify path avoids [1, 3] x [0, 2]
    for x, y in path:
        assert not (0.75 <= x <= 3.25 and -0.25 <= y <= 2.25)

    # Block the chosen side dynamically and verify replan
    mid_x, mid_y = path[len(path) // 2]
    _fill_box(arr, res, -6.0, -6.0, mid_x - 0.5, mid_x + 0.5, mid_y - 0.5, mid_y + 0.5, 100)
    msg.data = arr.flatten().tolist()
    assert planner.is_path_blocked(msg, path)

    new_path = planner.plan(msg, (0.0, 0.0), (4.5, 2.0))
    assert new_path is not None
    assert not planner.is_path_blocked(msg, new_path)


def test_astar_navigates_narrow_1m_maze_corridor_and_unknown_space():
    res = 0.05
    # 1.0m wide U-shaped corridor with unknown interior (-1)
    msg, arr = _make_grid(120, 120, res, -3.0, -3.0, default=-1)
    # Free corridor from x=-2..2, y=-2..2 walls
    _fill_box(arr, res, -3.0, -3.0, -2.5, 2.5, -2.5, 2.5, 0)
    # Outer walls
    _fill_box(arr, res, -3.0, -3.0, -2.5, -2.35, -2.5, 2.5, 100)
    _fill_box(arr, res, -3.0, -3.0, 2.35, 2.5, -2.5, 2.5, 100)
    _fill_box(arr, res, -3.0, -3.0, -2.5, 2.5, -2.5, -2.35, 100)
    _fill_box(arr, res, -3.0, -3.0, -2.5, 2.5, 2.35, 2.5, 100)
    # Inner wall creating 1.0m wide corridor on the west side (-2.35 to -1.35)
    _fill_box(arr, res, -3.0, -3.0, -1.35, -1.20, -1.35, 2.35, 100)
    msg.data = arr.flatten().tolist()

    planner = AStarPlanner()
    path = planner.plan(msg, (-1.85, 1.5), (0.5, 1.5))
    assert path is not None and len(path) >= 3
    # Must go south below y=-1.35 to get around the inner wall
    min_y = min(p[1] for p in path)
    assert min_y < -1.35
    assert not planner.is_path_blocked(msg, path)
