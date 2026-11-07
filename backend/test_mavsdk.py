import asyncio
from mavsdk import System


async def main():
    drone = System()

    print("Connecting to PX4 SITL...")

    await drone.connect(
        system_address="udpin://0.0.0.0:14540"
    )

    print("Waiting for PX4...")

    async for state in drone.core.connection_state():
        if state.is_connected:
            print("PX4 CONNECTED!")
            break

    async for battery in drone.telemetry.battery():
        print(f"Battery: {battery.remaining_percent}%")
        break

    async for position in drone.telemetry.position():
        print(
            "Position:",
            position.relative_altitude_m,
            "m"
        )
        break


if __name__ == "__main__":
    asyncio.run(main())
