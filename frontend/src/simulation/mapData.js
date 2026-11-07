// VAYUPUTRA AirMouse - Mission 2
// Indoor Scan & Tag - Simulation Map

export const mapData = {
  building: {
    width: 120,
    height: 80,
    name: "VAYUPUTRA INDOOR SAR TEST BUILDING",
  },

  entry: {
    id: "ENTRY",
    x: 8,
    y: 40,
  },

  exit: {
    id: "EXIT",
    x: 112,
    y: 40,
  },

  rooms: [
    {
      id: "R1",
      name: "ROOM 1",
      x: 20,
      y: 10,
      width: 24,
      height: 20,
      entryDoor: "D1",
      status: "PENDING",

      searchPoints: [
        { x: 25, y: 15 },
        { x: 37, y: 15 },
        { x: 37, y: 25 },
        { x: 25, y: 25 },
      ],

      survivor: null,
    },

    {
      id: "R2",
      name: "ROOM 2",
      x: 48,
      y: 10,
      width: 24,
      height: 20,
      entryDoor: "D2",
      status: "PENDING",

      searchPoints: [
        { x: 53, y: 15 },
        { x: 65, y: 15 },
        { x: 65, y: 25 },
        { x: 53, y: 25 },
      ],

      survivor: {
        id: "S1",
        x: 62,
        y: 23,
        confidence: 96,
      },
    },

    {
      id: "R3",
      name: "ROOM 3",
      x: 76,
      y: 10,
      width: 24,
      height: 20,
      entryDoor: "D3",
      status: "PENDING",

      searchPoints: [
        { x: 81, y: 15 },
        { x: 93, y: 15 },
        { x: 93, y: 25 },
        { x: 81, y: 25 },
      ],

      survivor: null,
    },

    {
      id: "R4",
      name: "ROOM 4",
      x: 34,
      y: 50,
      width: 24,
      height: 20,
      entryDoor: "D4",
      status: "PENDING",

      searchPoints: [
        { x: 39, y: 55 },
        { x: 51, y: 55 },
        { x: 51, y: 65 },
        { x: 39, y: 65 },
      ],

      survivor: {
        id: "S2",
        x: 48,
        y: 62,
        confidence: 91,
      },
    },

    {
      id: "R5",
      name: "ROOM 5",
      x: 64,
      y: 50,
      width: 24,
      height: 20,
      entryDoor: "D5",
      status: "PENDING",

      searchPoints: [
        { x: 69, y: 55 },
        { x: 81, y: 55 },
        { x: 81, y: 65 },
        { x: 69, y: 65 },
      ],

      survivor: null,
    },
  ],

  doors: [
    {
      id: "D1",
      roomId: "R1",
      x: 32,
      y: 30,
    },

    {
      id: "D2",
      roomId: "R2",
      x: 60,
      y: 30,
    },

    {
      id: "D3",
      roomId: "R3",
      x: 88,
      y: 30,
    },

    {
      id: "D4",
      roomId: "R4",
      x: 46,
      y: 50,
    },

    {
      id: "D5",
      roomId: "R5",
      x: 76,
      y: 50,
    },
  ],

  obstacles: [
    {
      id: "O1",
      x: 27,
      y: 19,
      width: 4,
      height: 4,
    },

    {
      id: "O2",
      x: 55,
      y: 20,
      width: 4,
      height: 4,
    },

    {
      id: "O3",
      x: 84,
      y: 18,
      width: 4,
      height: 4,
    },

    {
      id: "O4",
      x: 43,
      y: 58,
      width: 4,
      height: 4,
    },

    {
      id: "O5",
      x: 73,
      y: 60,
      width: 4,
      height: 4,
    },

    {
      id: "O6",
      x: 56,
      y: 40,
      width: 5,
      height: 4,
    },
  ],

  corridor: {
    y: 40,
    height: 12,
  },
};
