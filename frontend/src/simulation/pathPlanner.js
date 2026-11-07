// VAYUPUTRA AirMouse
// Indoor A* Path Planner

import { mapData } from "./mapData";

const GRID_SIZE = 2;

function key(x, y) {
  return `${x},${y}`;
}

function distance(a, b) {
  return Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
}

function isInsideBuilding(x, y) {
  return (
    x >= 0 &&
    x <= mapData.building.width &&
    y >= 0 &&
    y <= mapData.building.height
  );
}

function isInsideObstacle(x, y) {
  return mapData.obstacles.some((obstacle) => {
    return (
      x >= obstacle.x &&
      x <= obstacle.x + obstacle.width &&
      y >= obstacle.y &&
      y <= obstacle.y + obstacle.height
    );
  });
}

function isInsideRoomWall(x, y) {
  return mapData.rooms.some((room) => {
    const insideRoom =
      x >= room.x &&
      x <= room.x + room.width &&
      y >= room.y &&
      y <= room.y + room.height;

    if (!insideRoom) return false;

    // Allow movement inside rooms.
    return false;
  });
}

function isBlocked(x, y) {
  if (!isInsideBuilding(x, y)) {
    return true;
  }

  if (isInsideObstacle(x, y)) {
    return true;
  }

  return false;
}

function getNeighbors(node) {
  const directions = [
    { x: GRID_SIZE, y: 0 },
    { x: -GRID_SIZE, y: 0 },
    { x: 0, y: GRID_SIZE },
    { x: 0, y: -GRID_SIZE },
  ];

  return directions
    .map((direction) => ({
      x: node.x + direction.x,
      y: node.y + direction.y,
    }))
    .filter((point) => !isBlocked(point.x, point.y));
}

export function findPath(start, goal) {
  if (!start || !goal) {
    return [];
  }

  const openSet = [
    {
      x: start.x,
      y: start.y,
      g: 0,
      h: distance(start, goal),
      f: distance(start, goal),
    },
  ];

  const cameFrom = new Map();
  const gScore = new Map();

  gScore.set(key(start.x, start.y), 0);

  while (openSet.length > 0) {
    openSet.sort((a, b) => a.f - b.f);

    const current = openSet.shift();

    if (
      Math.abs(current.x - goal.x) <= GRID_SIZE &&
      Math.abs(current.y - goal.y) <= GRID_SIZE
    ) {
      return reconstructPath(cameFrom, current);
    }

    const neighbors = getNeighbors(current);

    for (const neighbor of neighbors) {
      const neighborKey = key(neighbor.x, neighbor.y);

      const tentativeG =
        (gScore.get(key(current.x, current.y)) ?? Infinity) + GRID_SIZE;

      if (tentativeG < (gScore.get(neighborKey) ?? Infinity)) {
        cameFrom.set(neighborKey, current);

        gScore.set(neighborKey, tentativeG);

        const h = distance(neighbor, goal);

        const existing = openSet.find(
          (node) => key(node.x, node.y) === neighborKey
        );

        if (!existing) {
          openSet.push({
            x: neighbor.x,
            y: neighbor.y,
            g: tentativeG,
            h,
            f: tentativeG + h,
          });
        }
      }
    }
  }

  return [];
}

function reconstructPath(cameFrom, current) {
  const path = [
    {
      x: current.x,
      y: current.y,
    },
  ];

  let currentKey = key(current.x, current.y);

  while (cameFrom.has(currentKey)) {
    const previous = cameFrom.get(currentKey);

    path.unshift({
      x: previous.x,
      y: previous.y,
    });

    currentKey = key(previous.x, previous.y);
  }

  return path;
}

export function findRoomDoor(roomId) {
  const room = mapData.rooms.find((item) => item.id === roomId);

  if (!room) return null;

  return mapData.doors.find(
    (door) => door.id === room.entryDoor
  );
}

export function findPathToRoomDoor(start, roomId) {
  const door = findRoomDoor(roomId);

  if (!door) {
    return [];
  }

  return findPath(start, {
    x: door.x,
    y: door.y,
  });
}

export function findPathToExit(start) {
  return findPath(start, {
    x: mapData.exit.x,
    y: mapData.exit.y,
  });
}

export function isPathBlocked(path) {
  if (!path || path.length === 0) {
    return true;
  }

  return path.some((point) =>
    isBlocked(point.x, point.y)
  );
}

export function replan(start, goal) {
  const newPath = findPath(start, goal);

  return {
    success: newPath.length > 0,
    path: newPath,
    message:
      newPath.length > 0
        ? "ALTERNATE PATH GENERATED"
        : "NO VALID PATH FOUND",
  };
}
