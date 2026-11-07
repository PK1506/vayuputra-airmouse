// VAYUPUTRA AirMouse
// Mission 2 - Indoor Scan & Tag
// Room-by-room mission manager

import { mapData } from "./mapData";
import {
  findPath,
  findRoomDoor,
  findPathToExit,
} from "./pathPlanner";

export const MISSION_STATES = {
  IDLE: "IDLE",
  TAKEOFF: "TAKEOFF",
  NAVIGATING_TO_ROOM: "NAVIGATING_TO_ROOM",
  AT_DOOR: "AT_DOOR",
  ENTERING_ROOM: "ENTERING_ROOM",
  SCANNING_ROOM: "SCANNING_ROOM",
  SURVIVOR_DETECTED: "SURVIVOR_DETECTED",
  RETURNING_TO_DOOR: "RETURNING_TO_DOOR",
  EXITING_ROOM: "EXITING_ROOM",
  NAVIGATING_TO_NEXT_ROOM: "NAVIGATING_TO_NEXT_ROOM",
  REPLANNING: "REPLANNING",
  RETURNING_TO_EXIT: "RETURNING_TO_EXIT",
  EXITING_BUILDING: "EXITING_BUILDING",
  MISSION_COMPLETE: "MISSION_COMPLETE",
  ABORTED: "ABORTED",
};

export function createInitialMission() {
  return {
    state: MISSION_STATES.IDLE,

    currentRoomIndex: 0,

    currentRoom: null,

    currentDoor: null,

    entryDoor: null,

    scannedRooms: [],

    survivors: [],

    progress: 0,

    currentTask: "READY TO START",

    nextTask: "START MISSION",

    path: [],

    travelledPath: [],

    missionQueue: mapData.rooms.map((room) => room.id),

    message: "System ready",
  };
}

export function startMission(mission, dronePosition) {
  if (!mission) {
    return createInitialMission();
  }

  const firstRoom = mapData.rooms[0];

  if (!firstRoom) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: "No accessible rooms found",
    };
  }

  const door = findRoomDoor(firstRoom.id);

  if (!door) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: `Door not found for ${firstRoom.id}`,
    };
  }

  const path = findPath(dronePosition, {
    x: door.x,
    y: door.y,
  });

  return {
    ...mission,

    state: MISSION_STATES.NAVIGATING_TO_ROOM,

    currentRoom: firstRoom.id,

    currentDoor: door.id,

    entryDoor: null,

    path,

    currentTask: `NAVIGATING TO ${firstRoom.id}`,

    nextTask: `REACH ${door.id}`,

    message: `Heading to ${firstRoom.id} through ${door.id}`,
  };
}

export function reachRoomDoor(mission) {
  if (!mission.currentRoom) {
    return mission;
  }

  const door = findRoomDoor(mission.currentRoom);

  if (!door) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: "Required room door not found",
    };
  }

  return {
    ...mission,

    state: MISSION_STATES.AT_DOOR,

    currentDoor: door.id,

    currentTask: `AT DOOR ${door.id}`,

    nextTask: `ENTER ${mission.currentRoom}`,

    message: `Door ${door.id} reached`,
  };
}

export function enterRoom(mission) {
  const room = mapData.rooms.find(
    (item) => item.id === mission.currentRoom
  );

  if (!room) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: "Room data unavailable",
    };
  }

  // IMPORTANT:
  // Store the exact door used to enter the room.
  const entryDoor = mission.currentDoor;

  return {
    ...mission,

    state: MISSION_STATES.ENTERING_ROOM,

    entryDoor,

    currentTask: `ENTERING ${room.id}`,

    nextTask: `SCAN ${room.id}`,

    message: `${room.id} entered through ${entryDoor}`,
  };
}

export function startRoomScan(mission) {
  const room = mapData.rooms.find(
    (item) => item.id === mission.currentRoom
  );

  if (!room) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: "Room not found",
    };
  }

  return {
    ...mission,

    state: MISSION_STATES.SCANNING_ROOM,

    currentTask: `SCANNING ${room.id}`,

    nextTask: `RETURN THROUGH ${mission.entryDoor}`,

    message: `Scanning ${room.id}`,
  };
}

export function detectSurvivor(mission) {
  const room = mapData.rooms.find(
    (item) => item.id === mission.currentRoom
  );

  if (!room || !room.survivor) {
    return mission;
  }

  const survivorExists = mission.survivors.some(
    (survivor) => survivor.id === room.survivor.id
  );

  if (survivorExists) {
    return mission;
  }

  const survivor = {
    ...room.survivor,

    roomId: room.id,

    status: "TAGGED",

    timestamp: new Date().toLocaleTimeString(),
  };

  return {
    ...mission,

    state: MISSION_STATES.SURVIVOR_DETECTED,

    survivors: [
      ...mission.survivors,
      survivor,
    ],

    currentTask: `SURVIVOR DETECTED IN ${room.id}`,

    nextTask: `RETURN THROUGH ${mission.entryDoor}`,

    message: `Survivor ${survivor.id} detected`,
  };
}

export function completeRoomScan(mission) {
  const roomId = mission.currentRoom;

  if (!roomId) {
    return mission;
  }

  const alreadyScanned =
    mission.scannedRooms.includes(roomId);

  const scannedRooms = alreadyScanned
    ? mission.scannedRooms
    : [
        ...mission.scannedRooms,
        roomId,
      ];

  const progress =
    (scannedRooms.length / mapData.rooms.length) * 100;

  return {
    ...mission,

    state: MISSION_STATES.RETURNING_TO_DOOR,

    scannedRooms,

    progress,

    currentTask: `RETURNING TO ${mission.entryDoor}`,

    nextTask: "EXIT ROOM",

    message: `${roomId} scanned successfully`,
  };
}

export function returnToSameDoor(mission, dronePosition) {
  if (!mission.entryDoor) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: "Entry door information missing",
    };
  }

  const door = mapData.doors.find(
    (item) => item.id === mission.entryDoor
  );

  if (!door) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: `Entry door ${mission.entryDoor} not found`,
    };
  }

  const path = findPath(dronePosition, {
    x: door.x,
    y: door.y,
  });

  return {
    ...mission,

    state: MISSION_STATES.RETURNING_TO_DOOR,

    currentDoor: mission.entryDoor,

    path,

    currentTask: `RETURNING THROUGH ${mission.entryDoor}`,

    nextTask: "EXIT ROOM",

    message: `Returning through original door ${mission.entryDoor}`,
  };
}

export function exitRoom(mission) {
  const nextRoomIndex =
    mission.currentRoomIndex + 1;

  const hasMoreRooms =
    nextRoomIndex < mapData.rooms.length;

  if (!hasMoreRooms) {
    return {
      ...mission,

      state: MISSION_STATES.RETURNING_TO_EXIT,

      currentRoom: null,

      currentDoor: null,

      entryDoor: null,

      currentTask: "ALL ROOMS SCANNED",

      nextTask: "RETURN TO EXIT",

      message: "All required rooms scanned",
    };
  }

  const nextRoom =
    mapData.rooms[nextRoomIndex];

  const nextDoor =
    findRoomDoor(nextRoom.id);

  if (!nextDoor) {
    return {
      ...mission,
      state: MISSION_STATES.ABORTED,
      message: `Door not found for ${nextRoom.id}`,
    };
  }

  return {
    ...mission,

    state: MISSION_STATES.NAVIGATING_TO_NEXT_ROOM,

    currentRoom: nextRoom.id,

    currentDoor: nextDoor.id,

    entryDoor: null,

    currentRoomIndex: nextRoomIndex,

    currentTask: `NAVIGATING TO ${nextRoom.id}`,

    nextTask: `ENTER THROUGH ${nextDoor.id}`,

    message: `Moving to ${nextRoom.id}`,
  };
}

export function navigateToExit(
  mission,
  dronePosition
) {
  const path = findPathToExit(dronePosition);

  return {
    ...mission,

    state: MISSION_STATES.RETURNING_TO_EXIT,

    path,

    currentTask: "RETURNING TO EXIT",

    nextTask: "REACH EXIT POINT",

    message: "All rooms complete. Returning to exit.",
  };
}

export function completeMission(mission) {
  return {
    ...mission,

    state: MISSION_STATES.MISSION_COMPLETE,

    progress: 100,

    currentTask: "MISSION COMPLETE",

    nextTask: "RESET SIMULATION",

    path: [],

    message:
      "All required rooms scanned and exit reached.",
  };
}

export function abortMission(mission) {
  return {
    ...mission,

    state: MISSION_STATES.ABORTED,

    currentTask: "MISSION ABORTED",

    nextTask: "RESET SIMULATION",

    message: "Mission manually aborted.",
  };
}

export function resetMission() {
  return createInitialMission();
}
