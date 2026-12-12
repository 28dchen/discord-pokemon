import os
import io
import threading
from datetime import datetime
from typing import Optional

import boto3
from pyboy import PyBoy
from google.cloud import datastore
from PIL import Image, ImageDraw

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROM_PATH = os.path.join(BASE_DIR, 'pokemon.gbc')
INITIAL_STATE_PATH = os.path.join(BASE_DIR, 'pokemon.gbc.state')

BUTTON_MAPPING = {
    'w': 'up',
    'a': 'left',
    's': 'down',
    'd': 'right',
    'j': 'a',
    'k': 'b',
    'enter': 'start',
    'e': 'start',
    'space': 'select',
    'v': 'select'
}

_pyboy_instance: Optional[PyBoy] = None
_pyboy_lock = threading.Lock()
_action_lock = threading.Lock()

DATASTORE_ENTITY_KIND = 'GameState'
DATASTORE_ENTITY_KEY = 'pokemon_game'
DATASTORE_USER_KIND = 'User'
ALL_PYBOY_BUTTONS = ("up", "left", "down", "right", "a", "b", "start", "select")
R2_OBJECT_PREFIX = "saves"

_r2_client = None
_r2_lock = threading.Lock()


def release_all_buttons(pyboy: PyBoy, flush_ticks: int = 0) -> None:
    """
    Ensure no button remains stuck after loading/saving state.
    """
    for pyboy_button in ALL_PYBOY_BUTTONS:
        pyboy.button_release(pyboy_button)
    for _ in range(flush_ticks):
        pyboy.tick()


def get_pyboy_instance() -> PyBoy:
    global _pyboy_instance

    if _pyboy_instance is None:
        with _pyboy_lock:
            if _pyboy_instance is None:
                _pyboy_instance = PyBoy(ROM_PATH, window='null')
                try:
                    # Try to load from Datastore first
                    if not load_state_from_datastore(_pyboy_instance):
                        # If no state in Datastore, try loading initial state from file
                        if os.path.exists(INITIAL_STATE_PATH):
                            print(f"Loading initial state from {INITIAL_STATE_PATH}")
                            with open(INITIAL_STATE_PATH, 'rb') as f:
                                _pyboy_instance.load_state(f)
                    release_all_buttons(_pyboy_instance)
                except Exception as e:
                    print(f"Could not load state: {e}")

    return _pyboy_instance


def save_state_to_datastore(pyboy: PyBoy) -> None:
    try:
        state_buf = io.BytesIO()
        pyboy.save_state(state_buf)
        state_data = state_buf.getvalue()

        client = datastore.Client()
        key = client.key(DATASTORE_ENTITY_KIND, DATASTORE_ENTITY_KEY)
        entity = datastore.Entity(key=key)
        entity['state_data'] = state_data
        entity['last_updated'] = datetime.utcnow()
        client.put(entity)

        print(f"Saved state ({len(state_data)} bytes)")
    except Exception as e:
        print(f"Failed to save state: {e}")


def load_state_from_datastore(pyboy: PyBoy) -> bool:
    try:
        client = datastore.Client()
        key = client.key(DATASTORE_ENTITY_KIND, DATASTORE_ENTITY_KEY)
        entity = client.get(key)

        if entity and 'state_data' in entity:
            state_buf = io.BytesIO(entity['state_data'])
            pyboy.load_state(state_buf)
            print(f"Loaded state (updated: {entity.get('last_updated')})")
            return True
        return False
    except Exception as e:
        print(f"Failed to load state: {e}")
        return False


def normalize_username(username: str) -> str:
    """
    Normalize username for case-insensitive uniqueness checks.
    """
    return " ".join(username.strip().split()).lower()


def is_username_allowed(username: str) -> bool:
    """
    Username must be non-empty and cannot contain the letter b.
    """
    normalized = normalize_username(username)
    return bool(normalized) and 'b' not in normalized


def get_invalid_username_gif() -> bytes:
    """
    Generate a small animated GIF for invalid username responses.
    """
    frames = []
    for bg_color in ((120, 20, 20), (90, 10, 10)):
        image = Image.new("RGB", (360, 90), color=bg_color)
        draw = ImageDraw.Draw(image)
        draw.text((18, 36), "Invalid username", fill=(255, 255, 255))
        frames.append(image)

    gif_buf = io.BytesIO()
    frames[0].save(
        gif_buf,
        format='GIF',
        save_all=True,
        append_images=frames[1:],
        duration=350,
        loop=0
    )
    return gif_buf.getvalue()


def get_input_username_gif() -> bytes:
    """
    Generate a small animated GIF telling the user to input their username.
    Shown when accessing a .gif URL without a username in the path (e.g. /b.gif).
    """
    frames = []
    for bg_color in ((20, 60, 120), (10, 40, 90)):
        image = Image.new("RGB", (400, 90), color=bg_color)
        draw = ImageDraw.Draw(image)
        draw.text((18, 36), "Input your username (e.g. /username/b.gif)", fill=(255, 255, 255))
        frames.append(image)

    gif_buf = io.BytesIO()
    frames[0].save(
        gif_buf,
        format='GIF',
        save_all=True,
        append_images=frames[1:],
        duration=350,
        loop=0
    )
    return gif_buf.getvalue()


def get_invalid_input_gif() -> bytes:
    """
    Generate a small animated GIF for invalid command format.
    Command must start with 'b' (e.g. baswd.gif, not aswd.gif).
    """
    frames = []
    for bg_color in ((120, 80, 20), (90, 60, 10)):
        image = Image.new("RGB", (420, 90), color=bg_color)
        draw = ImageDraw.Draw(image)
        draw.text((18, 36), "Invalid input (use b prefix, e.g. baswd.gif)", fill=(255, 255, 255))
        frames.append(image)

    gif_buf = io.BytesIO()
    frames[0].save(
        gif_buf,
        format='GIF',
        save_all=True,
        append_images=frames[1:],
        duration=350,
        loop=0
    )
    return gif_buf.getvalue()


def is_username_registered(username: str) -> bool:
    """
    Check whether a username already exists in Datastore.
    """
    normalized = normalize_username(username)
    if not normalized:
        return False

    try:
        client = datastore.Client()
        key = client.key(DATASTORE_USER_KIND, normalized)
        return client.get(key) is not None
    except Exception as e:
        print(f"Failed to check username registration: {e}")
        return False


def _get_r2_bucket_name() -> str:
    bucket = os.getenv("R2_BUCKET_NAME", "").strip()
    if not bucket:
        raise RuntimeError("Missing R2_BUCKET_NAME")
    return bucket


def _get_r2_client():
    global _r2_client

    if _r2_client is None:
        with _r2_lock:
            if _r2_client is None:
                endpoint = os.getenv("R2_ENDPOINT_URL", "").strip()
                access_key = os.getenv("R2_ACCESS_KEY_ID", "").strip()
                secret_key = os.getenv("R2_SECRET_ACCESS_KEY", "").strip()

                if not endpoint or not access_key or not secret_key:
                    raise RuntimeError(
                        "Missing R2 configuration. Required: R2_ENDPOINT_URL, "
                        "R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY"
                    )

                _r2_client = boto3.client(
                    "s3",
                    endpoint_url=endpoint,
                    aws_access_key_id=access_key,
                    aws_secret_access_key=secret_key,
                    region_name="auto",
                )

    return _r2_client


def build_user_save_object_key(username_normalized: str) -> str:
    timestamp = datetime.utcnow().strftime("%Y%m%dT%H%M%S%f")
    return f"{R2_OBJECT_PREFIX}/{username_normalized}/{timestamp}.state"


def upload_save_to_r2(object_key: str, state_data: bytes) -> None:
    client = _get_r2_client()
    client.put_object(
        Bucket=_get_r2_bucket_name(),
        Key=object_key,
        Body=state_data,
        ContentType="application/octet-stream",
    )


def download_save_from_r2(object_key: str) -> bytes:
    client = _get_r2_client()
    response = client.get_object(Bucket=_get_r2_bucket_name(), Key=object_key)
    return response["Body"].read()


def delete_save_from_r2(object_key: str) -> None:
    client = _get_r2_client()
    client.delete_object(Bucket=_get_r2_bucket_name(), Key=object_key)


def _save_pyboy_state_bytes(pyboy: PyBoy) -> bytes:
    state_buf = io.BytesIO()
    pyboy.save_state(state_buf)
    return state_buf.getvalue()


def _load_user_state(pyboy: PyBoy, current_save_file: str) -> None:
    if current_save_file == 'default':
        if not os.path.exists(INITIAL_STATE_PATH):
            raise FileNotFoundError(f"Initial state file not found: {INITIAL_STATE_PATH}")
        with open(INITIAL_STATE_PATH, 'rb') as state_file:
            pyboy.load_state(state_file)
    else:
        state_data = download_save_from_r2(current_save_file)
        pyboy.load_state(io.BytesIO(state_data))

    release_all_buttons(pyboy, flush_ticks=2)


def _resolve_command_action(command: str) -> Optional[str]:
    if command == 'b':
        return None

    if command.startswith('b'):
        after_b = command[1:]
        valid_buttons = sorted(BUTTON_MAPPING.keys(), key=len, reverse=True)
        for btn in valid_buttons:
            if after_b.startswith(btn):
                return btn
        raise ValueError(
            f"Invalid command: {command}. Valid commands: b, b[action], or "
            f"{', '.join(BUTTON_MAPPING.keys())}"
        )

    if command in BUTTON_MAPPING:
        return command

    raise ValueError(
        f"Invalid command: {command}. Valid commands: b, b[action], or "
        f"{', '.join(BUTTON_MAPPING.keys())}"
    )


def _capture_idle_gif(pyboy: PyBoy) -> bytes:
    frames = []
    for frame_num in range(60):
        pyboy.tick()
        if frame_num % 6 == 0:
            frames.append(pyboy.screen.image.copy())
    return screen_to_gif_bytes(frames)


def _press_button_and_capture_gif(pyboy: PyBoy, button: str) -> bytes:
    pyboy_button = BUTTON_MAPPING[button]
    release_all_buttons(pyboy, flush_ticks=2)
    pyboy.button_press(pyboy_button)

    for _ in range(5):
        pyboy.tick()

    release_all_buttons(pyboy, flush_ticks=2)

    frames = []
    for frame_num in range(300):
        pyboy.tick()
        if frame_num % 6 == 0:
            frames.append(pyboy.screen.image.copy())

    return screen_to_gif_bytes(frames)


def handle_user_command(username: str, command: str) -> bytes:
    """
    Execute one command against a user-specific save lifecycle.
    """
    username_normalized = normalize_username(username)
    if not is_username_allowed(username):
        raise ValueError("Invalid username")

    action = _resolve_command_action(command)

    with _action_lock:
        client = datastore.Client()
        user_key = client.key(DATASTORE_USER_KIND, username_normalized)
        user_entity = client.get(user_key)
        if user_entity is None:
            raise ValueError("Invalid username")

        current_save_file = user_entity.get('current_save_file', 'default')

        pyboy = get_pyboy_instance()
        _load_user_state(pyboy, current_save_file)

        if action is None:
            return _capture_idle_gif(pyboy)

        gif_bytes = _press_button_and_capture_gif(pyboy, action)

        new_state_bytes = _save_pyboy_state_bytes(pyboy)
        new_save_file = build_user_save_object_key(username_normalized)
        upload_save_to_r2(new_save_file, new_state_bytes)

        previous_save_file = current_save_file
        user_entity['current_save_file'] = new_save_file
        user_entity['last_updated'] = datetime.utcnow()
        client.put(user_entity)

        if previous_save_file and previous_save_file != 'default' and previous_save_file != new_save_file:
            try:
                delete_save_from_r2(previous_save_file)
            except Exception as e:
                print(f"Failed to delete old save '{previous_save_file}': {e}")

        return gif_bytes


def register_user(username: str) -> tuple[bool, str]:
    """
    Register a user if username is available.
    Returns (created, message).
    """
    username_display = " ".join(username.strip().split())
    username_normalized = normalize_username(username)

    if not username_normalized:
        return False, "Username cannot be empty"
    if 'b' in username_normalized:
        return False, "Username cannot contain the letter b."

    try:
        client = datastore.Client()
        key = client.key(DATASTORE_USER_KIND, username_normalized)

        with client.transaction():
            existing_user = client.get(key)
            if existing_user is not None:
                return False, "Name is registered. Please choose a new one."

            entity = datastore.Entity(key=key)
            entity['username'] = username_display
            entity['username_normalized'] = username_normalized
            entity['current_save_file'] = 'default'
            entity['created_at'] = datetime.utcnow()
            client.put(entity)

        return True, f"User '{username_display}' has been created."
    except Exception as e:
        print(f"Failed to register user: {e}")
        return False, "Unable to register user right now. Please try again."


def screen_to_gif_bytes(images: list) -> bytes:
    gif_buf = io.BytesIO()
    images[0].save(
        gif_buf,
        format='GIF',
        save_all=True,
        append_images=images[1:],
        duration=100,
        loop=0
    )
    return gif_buf.getvalue()


def handle_button_press(button: str) -> bytes:
    if button not in BUTTON_MAPPING:
        raise ValueError(f"Invalid button: {button}")

    with _action_lock:
        pyboy = get_pyboy_instance()
        gif_bytes = _press_button_and_capture_gif(pyboy, button)
        save_state_to_datastore(pyboy)
        return gif_bytes


def get_current_state_gif() -> bytes:
    """
    Get a GIF of the current state without pressing any buttons.
    Does not save state (avoids advancing time persistently).
    """
    with _action_lock:
        pyboy = get_pyboy_instance()
        return _capture_idle_gif(pyboy)


def is_pyboy_loaded() -> bool:
    global _pyboy_instance
    with _pyboy_lock:
        return _pyboy_instance is not None


def reset_game_state() -> None:
    global _pyboy_instance

    with _action_lock:
        try:
            client = datastore.Client()
            key = client.key(DATASTORE_ENTITY_KIND, DATASTORE_ENTITY_KEY)
            client.delete(key)
            print("Deleted saved state")
        except Exception as e:
            print(f"Failed to delete state: {e}")

        with _pyboy_lock:
            if _pyboy_instance is not None:
                _pyboy_instance.stop()
                _pyboy_instance = None
            print("Reset PyBoy instance")
