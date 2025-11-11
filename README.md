# GPIO Remote Daemon API

A lightweight, secure REST API daemon for remote GPIO control on Linux systems with GPIO support (Raspberry Pi, embedded Linux devices, etc.). Perfect for home automation, IoT projects, and remote device control.

## Features

- **Modern GPIO Interface**: Uses libgpiod (not deprecated sysfs)
- **RESTful API**: Clean HTTP endpoints for GPIO control
- **Secure Authentication**: SHA-256 hashed token-based authentication
- **Friendly Pin Names**: Map GPIO pins to meaningful names (e.g., "door_strike", "outdoor_light")
- **Device Type System**:
  - **Trigger devices**: Momentary activation (door strikes, garage doors)
  - **Switch devices**: Persistent on/off control (lights, relays)
- **State Persistence**: Switch devices remember their state across restarts
- **Active-Low Support**: Built-in support for active-low logic (relays, opto-isolators)
- **Home Assistant Ready**: Easy integration with Home Assistant
- **Docker Deployment**: Containerized with GPIO device pass-through
- **Async Operations**: Non-blocking trigger operations with concurrent request protection

## Quick Start

### Prerequisites

- Linux system with GPIO support (Raspberry Pi, etc.)
- Docker and Docker Compose
- Access to GPIO device (`/dev/gpiochip0`)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/pmokbel/libgpiod-relay-rest-api.git
cd libgpiod-relay-rest-api
```

2. Copy and configure the example config:
```bash
cp config.example.json config.json
```

3. Generate an API token hash:
```bash
./generate-token-hash.sh "your-secret-token"
```

4. Update `config.json` with your token hash and GPIO pin definitions

5. Run with Docker Compose:
```bash
docker-compose up -d
```

The API will be available at `http://localhost:8080`

## Configuration

### config.json Structure

```json
{
  "api_token_hash": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "gpio_chip": "/dev/gpiochip0",
  "devices": {
    "door_strike": {
      "gpio": "GPIO26",
      "type": "trigger",
      "trigger_duration_ms": 200,
      "active_low": true,
      "description": "Door strike relay"
    },
    "outdoor_light": {
      "gpio": "GPIO17",
      "type": "switch",
      "description": "Outdoor light control"
    }
  }
}
```

### Device Types

- **`trigger`**: Momentary activation devices (door strikes, garage openers)
  - Allowed operations: `read`, `trigger`
  - Requires `trigger_duration_ms` field

- **`switch`**: Persistent on/off devices (lights, relays)
  - Allowed operations: `read`, `on`, `off`
  - State persists across restarts

### Active-Low Logic

Many relays use active-low logic where LOW (0V) = active. Set `"active_low": true` to invert the logic:

- With `active_low: true`: API "on" → 0V on pin → relay activates
- With `active_low: false`: API "on" → 3.3V on pin → normal behavior

## API Reference

All endpoints require `Authorization` header with your token.

### Version Information
```bash
GET /api/version
# Returns: {"version": "1.0.0", "api": "GPIO Relay API"}
```

### List Devices
```bash
GET /api/devices
Authorization: your-secret-token
# Returns: {"devices": {...}}
```

### Get Device State
```bash
GET /api/devices/{device_id}
Authorization: your-secret-token
# Returns: {"id": "outdoor_light", "state": "on"}
```

### Control Devices

#### Unified Endpoint (Recommended)
```bash
# Turn switch on/off
POST /api/devices/{device_id}
Authorization: your-secret-token
Content-Type: application/json
{"state": "on"}  # or "off" or "trigger"

# Trigger device
POST /api/devices/{device_id}
Authorization: your-secret-token
Content-Type: application/json
{"state": "trigger"}
```

#### Alternative: /api/cmd Endpoint
```bash
POST /api/cmd
Authorization: your-secret-token
Content-Type: application/json
{"id": "door_strike", "state": "trigger"}
```

#### Convenience Endpoints
```bash
# Switch operations
PUT /api/devices/{device_id}/on
PUT /api/devices/{device_id}/off

# Trigger operations
PUT /api/devices/{device_id}/trigger
```

## Home Assistant Integration

### Switch Device (Persistent State)

```yaml
# configuration.yaml
switch:
  - platform: rest
    name: "Outdoor Light"
    resource: "http://192.168.1.100:8080/api/devices/outdoor_light"
    state_resource: "http://192.168.1.100:8080/api/devices/outdoor_light"
    is_on_template: '{{ value_json.state == "on" }}'
    headers:
      Authorization: !secret gpio_api_token
    body_on: '{"state": "on"}'
    body_off: '{"state": "off"}'
```

### Trigger Device (Button)

```yaml
# configuration.yaml
rest_command:
  unlock_front_door:
    url: "http://192.168.1.100:8080/api/devices/door_strike/trigger"
    method: PUT
    headers:
      Authorization: !secret gpio_api_token

# automations.yaml
automation:
  - alias: "Front Door Unlock Button"
    trigger:
      - platform: state
        entity_id: input_button.unlock_front_door
    action:
      - service: rest_command.unlock_front_door
```

Store your token in `secrets.yaml`:
```yaml
gpio_api_token: "your-secret-token-here"
```

## Development

### Running Locally

```bash
# Install dependencies
pip install -r requirements.txt

# Run with custom config
python server.py --config /path/to/config.json

# Or use default config.json
python server.py
```

### Building Docker Image

```bash
docker-compose build
```

### Version Bumping

```bash
./bump_version.sh 1.0.1
git push origin v1.0.1
```

## Security Notes

- Never commit `config.json` with production tokens
- Use strong, random tokens for production
- The API token is sent as plaintext; use HTTPS in production
- Token hash uses SHA-256 for server-side validation
- Example token hash (`9f86d081...`) is for token "test"

## Requirements

- Python 3.11+
- FastAPI
- libgpiod (Python bindings)
- Uvicorn
- Linux with GPIO support

## Architecture

- **Framework**: FastAPI (modern async Python web framework)
- **GPIO Library**: libgpiod (modern kernel interface)
- **Server**: Uvicorn (ASGI server)
- **Container**: Docker with device pass-through
- **Security**: Token-based authentication with SHA-256 hashing

## Documentation

- [SETUP.md](SETUP.md) - Detailed setup and deployment guide
- [CLAUDE.md](CLAUDE.md) - Developer documentation and architecture details

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Support

- Report issues on the [GitHub issue tracker](https://github.com/pmokbel/libgpiod-relay-rest-api/issues)
- Check documentation for common questions

## Acknowledgments

- Built with [FastAPI](https://fastapi.tiangolo.com/)
- Uses [libgpiod](https://git.kernel.org/pub/scm/libs/libgpiod/libgpiod.git/) for modern GPIO access