# GPIO API Setup Guide

## Quick Start

### 1. Create Configuration File

```bash
cp config.example.json config.json
```

### 2. Generate Your API Token Hash

**Option 1: Use the helper script**
```bash
./generate-token-hash.sh
# Or pass token as argument:
./generate-token-hash.sh "your-secret-token"
```

**Option 2: Manual command**
```bash
TOKEN="your-secret-token"
echo -n "$TOKEN" | sha256sum | cut -d' ' -f1
```

Copy the output hash.

### 3. Edit config.json

```bash
nano config.json  # or vim, or any editor
```

Update the following:
- `api_token_hash`: Paste your generated hash from step 2
- `pins`: Configure your GPIO pins with names, type, and trigger durations

Example:
```json
{
  "api_token_hash": "your_hash_here",
  "gpio_chip": "/dev/gpiochip0",
  "devices": {
    "door_strike": {
      "gpio": "GPIO26",
      "type": "trigger",
      "trigger_duration_ms": 3500,
      "description": "Door strike relay"
    },
    "led_control": {
      "gpio": "GPIO17",
      "type": "switch",
      "description": "LED on/off control"
    }
  }
}
```

**Important Configuration Details:**
- `gpio`: Use string format "GPIO##" (e.g., "GPIO26")
- `type`: Pin type - either "trigger" or "switch"
  - `"trigger"` - Allows read and trigger operations (door strikes, garage doors)
  - `"switch"` - Allows read, on, and off operations (lights, relays)
- `trigger_duration_ms`: Required only if type is "trigger"
- `active_low`: (optional) Set to `true` for active-low logic (relay triggers on LOW/0V)
  - Most relays and opto-isolators use active-low logic
  - If "on" shows no voltage and "off" shows voltage, set `"active_low": true`
  - Defaults to `false` (normal logic)
- Read operation is always allowed for both types

### 4. Build and Run

```bash
docker-compose build
docker-compose up -d
```

### 5. Test the API

```bash
# List configured pins
curl http://localhost:8080/api/devices \
  -H "Authorization: your-secret-token"

# Trigger a trigger (door strike - type: trigger)
curl -X POST http://localhost:8080/api/devices/door_strike/trigger \
  -H "Authorization: your-secret-token"

# Turn on (LED - type: switch)
curl -X POST http://localhost:8080/api/devices/led_control/on \
  -H "Authorization: your-secret-token"

# Turn off (LED - type: switch)
curl -X POST http://localhost:8080/api/devices/led_control/off \
  -H "Authorization: your-secret-token"

# Read any pin (always allowed)
curl -X GET http://localhost:8080/api/devices/door_strike/read \
  -H "Authorization: your-secret-token"

# Test permission denial (should return 403)
# Try to switch a trigger-type pin
curl -X POST http://localhost:8080/api/devices/door_strike/on \
  -H "Authorization: your-secret-token"
```

## Troubleshooting

### Permission Denied on GPIO
Check that the docker user is in the gpio group (GID 986). On your Raspberry Pi:
```bash
ls -la /dev/gpiochip0
```

If the GID is different, update the Dockerfile line:
```dockerfile
RUN groupadd -g YOUR_GID gpio || true && \
```

### Config Not Loading
Check that config.json exists and is mounted:
```bash
docker-compose exec gpio-relay-api cat /app/config.json
```

### 401 Unauthorized
Verify your token hash matches:
```bash
TOKEN="your-secret-token"
echo -n "$TOKEN" | sha256sum | cut -d' ' -f1
# Compare this output with api_token_hash in config.json
```

### 403 Forbidden (Operation Not Allowed)
Check the pin's `type` in config.json. The error message will show the pin type:
```json
{"detail":"Operation 'switch' not allowed for device type 'trigger'"}
```

Each pin type supports different operations:
- Type "trigger": read, trigger
- Type "switch": read, on, off

Change the pin type if needed and restart the container.

## Security

- Never commit `config.json` to git (it's in `.gitignore`)
- Use a strong, random token for production
- Change the example token immediately
- Keep `config.example.json` with only test credentials
- Choose appropriate pin types:
  - Door strikes, garage doors: type "trigger"
  - Lights, fans, relays: type "switch"

## Adding More Pins

1. Edit `config.json`
2. Add new pin entries under `pins` with:
   - GPIO identifier (e.g., "GPIO22")
   - Type ("trigger" or "switch")
   - trigger duration (if type is "trigger")
   - Description

Example:
```json
"garage_door": {
  "gpio": "GPIO22",
  "type": "trigger",
  "trigger_duration_ms": 500,
  "active_low": true,
  "description": "Garage door opener (active-low relay)"
}
```

3. Restart the container: `docker-compose restart gpio-relay-api`

No rebuild required!

## Pin Type Examples

### Door Strike (trigger Type, Active-Low)
```json
"door_strike": {
  "gpio": "GPIO26",
  "type": "trigger",
  "trigger_duration_ms": 3500,
  "active_low": true,
  "description": "Electric door strike - momentary trigger (active-low relay)"
}
```
**Allowed operations:** read, trigger
**Note:** Most relays are active-low, so `active_low: true` is common

### Binary Relay (Switch Type, Active-Low)
```json
"light_relay": {
  "gpio": "GPIO17",
  "type": "switch",
  "active_low": true,
  "description": "Light relay - on/off control (active-low)"
}
```
**Allowed operations:** read, on, off

### LED (Switch Type, Normal Logic)
```json
"status_led": {
  "gpio": "GPIO18",
  "type": "switch",
  "active_low": false,
  "description": "Status LED - normal logic (HIGH=on)"
}
```
**Allowed operations:** read, on, off

### Garage Door (trigger Type)
```json
"garage_opener": {
  "gpio": "GPIO27",
  "type": "trigger",
  "trigger_duration_ms": 300,
  "description": "Garage door opener button"
}
```
**Allowed operations:** read, trigger

### Fan Control (Switch Type)
```json
"ceiling_fan": {
  "gpio": "GPIO22",
  "type": "switch",
  "description": "Ceiling fan control"
}
```
**Allowed operations:** read, on, off
