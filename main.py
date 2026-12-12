import os
import io

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, send_file, render_template, jsonify, request
import game_state

app = Flask(__name__)

# Configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, 'templates')
GIF_PATH = os.path.join(BASE_DIR, 'fox-2134636168.gif')
HI_FOX_PATH = os.path.join(BASE_DIR, 'hi-fox-2833869604.gif')
ARCTIC_FOX_PATH = os.path.join(BASE_DIR, 'animated-arctic-fox-jumping-bovi7ecrnloh6kjj-1987508291.gif')

# Headers to prevent caching (helps Discord re-fetch; required for embeds)
NOCACHE_HEADERS = {
    "Content-Disposition": "inline",
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0"
}


@app.route('/')
def index():
    """Render the username registration page."""
    return render_template('index.html')


@app.route('/api/register-user', methods=['POST'])
def register_user():
    """
    Register a username if it does not already exist.
    Initializes current_save_file to "default" for new users.
    """
    try:
        payload = request.get_json(silent=True) or {}
        username = payload.get('username', '')

        if not isinstance(username, str) or not username.strip():
            return jsonify({
                'status': 'error',
                'message': 'Username is required'
            }), 400
        
        normalized_username = game_state.normalize_username(username)
        if 'b' in normalized_username:
            return jsonify({
                'status': 'error',
                'message': 'Username cannot contain the letter b.'
            }), 400

        created, message = game_state.register_user(username)
        if created:
            return jsonify({
                'status': 'created',
                'message': message
            }), 201

        return jsonify({
            'status': 'exists',
            'message': message
        }), 409
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'Failed to register user: {str(e)}'
        }), 500


@app.route('/fox.gif')
def serve_fox_gif():
    """Serve the fox GIF at /fox.gif so Discord treats it as an animated GIF and autoplays."""
    return send_file(
        GIF_PATH,
        mimetype='image/gif',
        as_attachment=False
    ), 200, NOCACHE_HEADERS

@app.route('/hi-fox.gif')
def serve_hi_fox_gif():
    """Serve the hi-fox GIF."""
    return send_file(
        HI_FOX_PATH,
        mimetype='image/gif',
        as_attachment=False
    ), 200, NOCACHE_HEADERS


@app.route('/arctic-fox.gif')
def serve_arctic_fox_gif():
    """Serve the animated arctic fox jumping GIF."""
    return send_file(
        ARCTIC_FOX_PATH,
        mimetype='image/gif',
        as_attachment=False
    ), 200, NOCACHE_HEADERS


# PyBoy Pokemon Emulator Routes
@app.route('/<username>/<command>.gif')
def user_button_press(username, command):
    """
    Handle user-scoped button presses using per-user save files.
    Invalid usernames return an "Invalid username" GIF.
    """
    normalized_username = game_state.normalize_username(username)
    if (
        not game_state.is_username_allowed(username)
        or not normalized_username
        or not game_state.is_username_registered(username)
    ):
        invalid_gif = game_state.get_invalid_username_gif()
        return send_file(
            io.BytesIO(invalid_gif),
            mimetype='image/gif',
            as_attachment=False
        ), 200, NOCACHE_HEADERS

    if not command.startswith('b'):
        invalid_input_gif = game_state.get_invalid_input_gif()
        return send_file(
            io.BytesIO(invalid_input_gif),
            mimetype='image/gif',
            as_attachment=False
        ), 200, NOCACHE_HEADERS

    try:
        gif_bytes = game_state.handle_user_command(username, command)
        return send_file(
            io.BytesIO(gif_bytes),
            mimetype='image/gif',
            as_attachment=False
        ), 200, NOCACHE_HEADERS
    except ValueError as e:
        return f"Invalid command: {str(e)}", 404
    except FileNotFoundError as e:
        return f"Error: {str(e)}", 500
    except Exception as e:
        return f"Error processing user command: {str(e)}", 500


@app.route('/<button>.gif')
def button_press(button):
    """
    Direct access to /<button>.gif (e.g. /b.gif) has no username in the path.
    Return a GIF prompting the user to input their username (use /<username>/<command>.gif).
    """
    input_username_gif = game_state.get_input_username_gif()
    return send_file(
        io.BytesIO(input_username_gif),
        mimetype='image/gif',
        as_attachment=False
    ), 200, NOCACHE_HEADERS


@app.route('/health')
def health():
    """Health check endpoint - shows if PyBoy is loaded and ready."""
    return jsonify({
        'status': 'ok',
        'pyboy_loaded': game_state.is_pyboy_loaded() if hasattr(game_state, 'is_pyboy_loaded') else (game_state.get_pyboy_instance() is not None)
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10666)
