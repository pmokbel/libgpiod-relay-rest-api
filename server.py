#!/usr/bin/env python3
"""GPIO Relay API - Remote control API for GPIO devices"""
__version__ = "0.7.7"

import gpiod
from gpiod.line import Direction, Value
import json
import hashlib
import time
import threading
import argparse
from pathlib import Path
from fastapi import FastAPI, HTTPException, Header, BackgroundTasks, Depends
from pydantic import BaseModel, Field
from typing import Optional, Dict, Tuple, Set, Literal
import uvicorn

# === Request Models ===
class SetStateRequest(BaseModel):
    """Request body for setting device state"""
    state: Literal["on", "off", "trigger"] = Field(..., description="Desired state: 'on', 'off', or 'trigger'")

class CommandRequest(BaseModel):
    """Request body for /api/cmd endpoint"""
    id: str = Field(..., description="Device ID")
    state: Literal["on", "off", "trigger"] = Field(..., description="Desired state: 'on', 'off', or 'trigger'")

# === Configuration ===
class Config:
    """Configuration manager for GPIO API"""

    def __init__(self, config_path: Path = Path("config.json")):
        self.config_path = config_path
        self._config = self._load_config()

    def _load_config(self) -> dict:
        """Load configuration from JSON file"""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Config file not found at {self.config_path}")
        with open(self.config_path, 'r') as f:
            return json.load(f)

    @property
    def gpio_chip(self) -> str:
        """Get GPIO chip path"""
        return self._config['gpio_chip']

    @property
    def devices(self) -> dict:
        """Get all device configurations"""
        return self._config['devices']

    @property
    def api_token_hash(self) -> str:
        """Get API token hash"""
        return self._config['api_token_hash']

    def get_device_config(self, device_id: str) -> dict:
        """Get configuration for a specific device"""
        if device_id in self.devices:
            return self.devices[device_id]
        raise HTTPException(status_code=404, detail=f"Device '{device_id}' not found in config")

    def verify_token(self, token: Optional[str]) -> bool:
        """Verify token against hashed value in config"""
        if not token:
            return False
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        return token_hash == self.api_token_hash

# === GPIO Manager ===
class GPIOManager:
    """Manages GPIO line requests for persistent control"""

    STATE_FILE = Path("/app/gpio_state.json")

    def __init__(self, chip_path: str, device_configs: Dict):
        self.chip = gpiod.Chip(chip_path)
        self.device_configs = device_configs
        self.requests: Dict[str, Tuple[gpiod.LineRequest, int]] = {}
        self.triggering_pins: Set[str] = set()
        self.trigger_lock = threading.Lock()
        self._initialize_lines()

    def _load_state(self) -> Dict[str, str]:
        """Load saved device states from file (switch devices only)"""
        try:
            if self.STATE_FILE.exists():
                with open(self.STATE_FILE, 'r') as f:
                    return json.load(f)
        except Exception as e:
            print(f"Warning: Could not load state file: {e}")
        return {}

    def _save_state(self):
        """Save current device states to file (switch devices only)"""
        try:
            state = {}
            for device_id, device_config in self.device_configs.items():
                # Only save switch-type devices
                if device_config.get('type') == 'switch' and device_id in self.requests:
                    request, offset = self.requests[device_id]
                    value = request.get_value(offset)
                    state[device_id] = "on" if value == Value.ACTIVE else "off"

            with open(self.STATE_FILE, 'w') as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            print(f"Warning: Could not save state file: {e}")

    def _initialize_lines(self):
        """Request all configured GPIO lines at startup, restoring state for switch devices"""
        # Load saved state for switch devices
        saved_state = self._load_state()

        for device_id, device_config in self.device_configs.items():
            try:
                gpio_name = device_config['gpio']
                line_info = self.chip.get_line_info(gpio_name)
                offset = line_info.offset

                # Get active_low setting (defaults to False for normal logic)
                active_low = device_config.get('active_low', False)
                device_type = device_config.get('type', 'switch')

                # Determine initial value based on device type
                if device_type == 'switch' and device_id in saved_state:
                    # Restore saved state for switch devices
                    current_value = Value.ACTIVE if saved_state[device_id] == "on" else Value.INACTIVE
                    state_source = "restored"
                else:
                    # Trigger devices always start inactive, switches default to inactive
                    current_value = Value.INACTIVE
                    state_source = "default" if device_type == 'switch' else "trigger"

                # Request line as OUTPUT with determined value
                settings = gpiod.LineSettings(
                    direction=Direction.OUTPUT,
                    output_value=current_value,
                    active_low=active_low
                )

                request = self.chip.request_lines(
                    consumer="gpio-relay-api",
                    config={offset: settings}
                )

                self.requests[device_id] = (request, offset)
                active_low_str = " (active-low)" if active_low else ""
                state_str = "on" if current_value == Value.ACTIVE else "off"
                print(f"Initialized GPIO line: {device_id} ({gpio_name}) -> offset {offset}{active_low_str}, type={device_type}, state={state_str} ({state_source})")

            except Exception as e:
                print(f"Failed to initialize {device_id}: {e}")
                raise

    def set_high(self, device_id: str):
        """Set GPIO line to HIGH"""
        if device_id not in self.requests:
            raise ValueError(f"Device {device_id} not initialized")

        request, offset = self.requests[device_id]
        request.set_value(offset, Value.ACTIVE)

        # Save state for switch devices only
        device_config = self.device_configs.get(device_id, {})
        if device_config.get('type') == 'switch':
            self._save_state()

    def set_low(self, device_id: str):
        """Set GPIO line to LOW"""
        if device_id not in self.requests:
            raise ValueError(f"Device {device_id} not initialized")

        request, offset = self.requests[device_id]
        request.set_value(offset, Value.INACTIVE)

        # Save state for switch devices only
        device_config = self.device_configs.get(device_id, {})
        if device_config.get('type') == 'switch':
            self._save_state()

    def trigger(self, device_id: str, duration_ms: int):
        """Trigger GPIO line HIGH for duration then LOW"""
        if device_id not in self.requests:
            raise ValueError(f"Device {device_id} not initialized")

        request, offset = self.requests[device_id]
        request.set_value(offset, Value.ACTIVE)
        time.sleep(duration_ms / 1000.0)
        request.set_value(offset, Value.INACTIVE)

    def is_triggering(self, device_id: str) -> bool:
        """Check if device is currently triggering"""
        with self.trigger_lock:
            return device_id in self.triggering_pins

    def start_trigger(self, device_id: str, duration_ms: int):
        """Execute trigger in background (device already marked as triggering by service)"""
        try:
            # Execute the trigger
            self.trigger(device_id, duration_ms)
        finally:
            # Always unmark, even if trigger fails
            with self.trigger_lock:
                self.triggering_pins.discard(device_id)

    def get_state(self, device_id: str) -> str:
        """Get current state of GPIO line"""
        if device_id not in self.requests:
            raise ValueError(f"Device {device_id} not initialized")

        request, offset = self.requests[device_id]
        value = request.get_value(offset)
        return "on" if value == Value.ACTIVE else "off"


# === Device Service ===
class DeviceService:
    """Business logic layer for device operations"""

    def __init__(self, config: Config, gpio_manager: GPIOManager):
        self.config = config
        self.gpio = gpio_manager

    def _check_operation_allowed(self, device_config: dict, operation: str):
        """
        Check if an operation is allowed for the given device based on its type.
        Raises HTTP 403 if operation is not allowed.

        Device types and allowed operations:
        - 'trigger': Allows trigger
        - 'switch': Allows switch (on/off)
        """
        device_type = device_config.get('type')

        if not device_type:
            raise HTTPException(
                status_code=500,
                detail="Device configuration missing 'type' field"
            )

        # Type-based permissions
        if device_type == 'trigger' and operation == 'trigger':
            return
        elif device_type == 'switch' and operation == 'switch':
            return
        else:
            raise HTTPException(
                status_code=403,
                detail=f"Operation '{operation}' not allowed for device type '{device_type}'"
            )

    def set_device_on(self, device_id: str) -> dict:
        """Set device to on state"""
        device_config = self.config.get_device_config(device_id)
        self._check_operation_allowed(device_config, "switch")

        self.gpio.set_high(device_id)

        return {
            "id": device_id,
            "state": "on"
        }

    def set_device_off(self, device_id: str) -> dict:
        """Set device to off state"""
        device_config = self.config.get_device_config(device_id)
        self._check_operation_allowed(device_config, "switch")

        self.gpio.set_low(device_id)

        return {
            "id": device_id,
            "state": "off"
        }

    def set_device_state(self, device_id: str, state: str) -> dict:
        """Set device to specified state (on, off, or trigger)"""
        if state not in ["on", "off", "trigger"]:
            raise HTTPException(
                status_code=400,
                detail="State must be 'on', 'off', or 'trigger'"
            )

        # Route based on state
        if state == "on":
            return self.set_device_on(device_id)
        elif state == "off":
            return self.set_device_off(device_id)
        else:  # state == "trigger"
            return self.start_trigger(device_id)

    def start_trigger(self, device_id: str) -> dict:
        """Start async trigger operation - marks device as triggering immediately"""
        device_config = self.config.get_device_config(device_id)
        self._check_operation_allowed(device_config, "trigger")

        duration_ms = device_config.get('trigger_duration_ms')
        if duration_ms is None:
            raise HTTPException(
                status_code=400,
                detail="trigger_duration_ms not configured for this device"
            )

        # Check and mark as triggering atomically (before scheduling background task)
        with self.gpio.trigger_lock:
            if device_id in self.gpio.triggering_pins:
                raise HTTPException(
                    status_code=409,
                    detail=f"Device '{device_id}' is already triggering"
                )
            self.gpio.triggering_pins.add(device_id)

        return {
            "id": device_id,
            "action": "trigger",
            "duration_ms": duration_ms
        }

    def get_device_state(self, device_id: str) -> dict:
        """Get current device state"""
        device_config = self.config.get_device_config(device_id)
        state = self.gpio.get_state(device_id)

        return {
            "id": device_id,
            "state": state
        }

    def list_devices(self) -> dict:
        """List all configured devices"""
        return {"devices": self.config.devices}


# === Application Setup ===
# Singleton instances (initialized later)
_config: Optional[Config] = None
_gpio_manager: Optional[GPIOManager] = None
_device_service: Optional[DeviceService] = None

def initialize_app(config_path: Path = Path("config.json")):
    """Initialize application with configuration"""
    global _config, _gpio_manager, _device_service
    _config = Config(config_path)
    _gpio_manager = GPIOManager(_config.gpio_chip, _config.devices)
    _device_service = DeviceService(_config, _gpio_manager)

app = FastAPI(title="GPIO Relay API", version=__version__)

@app.on_event("startup")
async def startup_event():
    """Initialize app on startup if not already initialized"""
    if _config is None:
        initialize_app()

# === Dependency Injection ===
def get_config() -> Config:
    """Dependency: Get Config instance"""
    if _config is None:
        raise RuntimeError("Application not initialized. Call initialize_app() first.")
    return _config

def get_gpio_manager() -> GPIOManager:
    """Dependency: Get GPIOManager instance"""
    if _gpio_manager is None:
        raise RuntimeError("Application not initialized. Call initialize_app() first.")
    return _gpio_manager

def get_device_service() -> DeviceService:
    """Dependency: Get DeviceService instance"""
    if _device_service is None:
        raise RuntimeError("Application not initialized. Call initialize_app() first.")
    return _device_service

def verify_token(authorization: Optional[str] = Header(None)) -> None:
    """Dependency: Verify API token from Authorization header"""
    config = get_config()
    if not config.verify_token(authorization):
        raise HTTPException(status_code=401, detail="Unauthorized")

# === Endpoints ===

@app.put("/api/devices/{device_id}/on")
def set_device_on(
    device_id: str,
    service: DeviceService = Depends(get_device_service),
    _: None = Depends(verify_token)
):
    """Set device to on state"""
    return service.set_device_on(device_id)

@app.put("/api/devices/{device_id}/off")
def set_device_off(
    device_id: str,
    service: DeviceService = Depends(get_device_service),
    _: None = Depends(verify_token)
):
    """Set device to off state"""
    return service.set_device_off(device_id)

@app.put("/api/devices/{device_id}/trigger")
def trigger_device(
    device_id: str,
    background_tasks: BackgroundTasks,
    service: DeviceService = Depends(get_device_service),
    gpio: GPIOManager = Depends(get_gpio_manager),
    _: None = Depends(verify_token)
):
    """Trigger device for configured duration (async)"""
    # Validate and mark as triggering (synchronous)
    response = service.start_trigger(device_id)

    # Schedule actual GPIO trigger in background
    # Duration is already validated and in the response
    background_tasks.add_task(gpio.start_trigger, device_id, response["duration_ms"])

    return response

@app.get("/api/devices/{device_id}")
def get_device_state(
    device_id: str,
    service: DeviceService = Depends(get_device_service),
    _: None = Depends(verify_token)
):
    """Get current device state"""
    return service.get_device_state(device_id)

@app.post("/api/devices/{device_id}")
def set_device_state(
    device_id: str,
    request: SetStateRequest,
    background_tasks: BackgroundTasks,
    service: DeviceService = Depends(get_device_service),
    gpio: GPIOManager = Depends(get_gpio_manager),
    _: None = Depends(verify_token)
):
    """Set device state to on, off, or trigger"""
    response = service.set_device_state(device_id, request.state)

    # If it's a trigger operation, schedule background task
    # Duration is already in the response from validation
    if "action" in response and response["action"] == "trigger":
        background_tasks.add_task(gpio.start_trigger, device_id, response["duration_ms"])

    return response

@app.get("/api/devices")
def list_devices(
    service: DeviceService = Depends(get_device_service),
    _: None = Depends(verify_token)
):
    """List all configured devices"""
    return service.list_devices()

@app.get("/api/version")
def get_version():
    """Get API version"""
    return {"version": __version__, "api": "GPIO Relay API"}

@app.post("/api/cmd")
def execute_command(
    request: CommandRequest,
    background_tasks: BackgroundTasks,
    service: DeviceService = Depends(get_device_service),
    gpio: GPIOManager = Depends(get_gpio_manager),
    _: None = Depends(verify_token)
):
    """Unified command endpoint - device ID and state in body"""
    response = service.set_device_state(request.id, request.state)

    # If it's a trigger operation, schedule background task
    # Duration is already in the response from validation
    if "action" in response and response["action"] == "trigger":
        background_tasks.add_task(gpio.start_trigger, request.id, response["duration_ms"])

    return response

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="GPIO Relay API")
    parser.add_argument(
        "--config",
        type=str,
        default="config.json",
        help="Path to configuration file (default: config.json)"
    )
    args = parser.parse_args()

    # Initialize application with config path
    initialize_app(Path(args.config))

    # Run server
    uvicorn.run(app, host="0.0.0.0", port=8080)
