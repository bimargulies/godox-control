"""The CLI: scan / provision / state."""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import os
from pathlib import Path

from godox_mesh_bt import GodoxController, MeshState, StatusTimeout
from godox_mesh_bt.config_session import ConfigSession
from godox_mesh_bt.provisioning import ProvisioningSession
from godox_mesh_bt.scanner import is_mesh_node, scan, scan_unprovisioned
from godox_mesh_bt.state import resolve_mesh_state_path

CONFIG_DIR = Path.home() / ".config" / "godox-control"
MESH_STATE = CONFIG_DIR / "mesh_state.json"


def _print_state(state: MeshState) -> None:
    print(f"node address: {state.node_address:#06x}")
    print(f"provisioner:  {state.provisioner_address:#06x}")
    print(f"sequence:     {state.sequence_number}")
    print(f"network key:  {state.network_key}")
    print(f"app key:      {state.app_key}")


async def _scan() -> list[str]:
    devices = await scan(timeout=5.0)
    godox = [d for d in devices if is_mesh_node(d)]
    if not godox:
        print("No Godox light found in range.")
        return []
    for d in godox:
        print(f"{d.name or '(unnamed)'}  {d.address}  rssi {d.rssi}")
    return [d.address for d in godox]


async def _provision(args: argparse.Namespace) -> None:
    net_key = args.net_key.encode() if args.net_key else os.urandom(16)
    app_key = args.app_key.encode() if args.app_key else os.urandom(16)

    address = args.address
    if not address:
        print("Scanning for unprovisioned devices (factory-reset the light first)...")
        devices = await scan_unprovisioned(timeout=args.timeout)
        if not devices:
            print(
                "No unprovisioned devices found. Factory-reset the light and try again."
            )
            return
        address = devices[0].address
        print(f"Found {devices[0].name or '(unnamed)'} ({address})")

    print(f"Provisioning {address}...")
    session = ProvisioningSession(
        address=address,
        net_key=net_key,
        key_index=0,
        iv_index=0,
        unicast_address=args.node_addr,
    )
    state = await session.run()
    state = dataclasses.replace(state, app_key=app_key.hex())
    state.save(args.output)
    print(f"Provisioned. State saved to {args.output}")
    _print_state(state)

    print("Pushing the app key...")
    final = await ConfigSession(address=address, state=state).run()
    final.save(args.output)
    print("Rebind done; the light is ready to control.")


async def _state(args: argparse.Namespace) -> None:
    state_path = resolve_mesh_state_path(args.state)
    if state_path is None:
        print(f"No mesh state at {MESH_STATE}. Run 'godox-control provision' first.")
        return
    state = MeshState.load(state_path)
    print(f"State file: {state_path}")
    _print_state(state)
    address = args.address
    if not address:
        devices = await scan(timeout=5.0)
        godox = [d for d in devices if is_mesh_node(d)]
        if len(godox) == 1:
            address = godox[0].address
    if not address:
        print("(address unknown — run 'godox-control scan' to find it)")
        return
    try:
        controller = GodoxController(address, state_path)
        async with controller:
            try:
                resp = await controller.request_status()
                print(f"brightness: {resp.brightness}%")
                if resp.cct is not None:
                    print(f"cct: {resp.cct} K")
            except StatusTimeout:
                print("the light did not answer a status request (is it in range?)")
    except (OSError, RuntimeError) as exc:  # bleak/asyncio failures
        print(f"could not reach the light: {exc}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="godox-control",
        description="Control a Godox LE300Bi over Bluetooth Mesh.",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("scan", help="list the Godox lights in range")

    prov = sub.add_parser(
        "provision", help="provision a factory-reset light and rebind it"
    )
    prov.add_argument("--address", help="BLE address (skip scan if provided)")
    prov.add_argument(
        "--net-key", dest="net_key", help="network key hex (default: random)"
    )
    prov.add_argument("--app-key", dest="app_key", help="app key hex (default: random)")
    prov.add_argument(
        "--node-addr",
        dest="node_addr",
        type=int,
        default=2,
        help="unicast address to assign (default: 2)",
    )
    prov.add_argument(
        "--output", default=str(MESH_STATE), help="where to save the mesh state"
    )
    prov.add_argument(
        "--timeout", type=float, default=10.0, help="scan timeout in seconds"
    )

    st = sub.add_parser("state", help="print the light's current state")
    st.add_argument("--address", help="BLE address (skip the scan if provided)")
    st.add_argument("--state", help="path to mesh state JSON")

    args = parser.parse_args(argv)

    if args.command == "scan":
        asyncio.run(_scan())
    elif args.command == "provision":
        asyncio.run(_provision(args))
    elif args.command == "state":
        asyncio.run(_state(args))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
