import asyncio
from mavsdk import System


async def main():
    drone = System()

    print("Connecting to PX4 SITL...")

    await drone.connect(
        system_address="udpin://0.0.0.0:14540"
    )

    print("Waiting for drone connection...")

    async for state in drone.core.connection_state():
        if state.is_connected:
            print("✅ Drone connected!")
            break


if __name__ == "__main__":
    asyncio.run(main())
