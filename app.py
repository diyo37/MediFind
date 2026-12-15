"""Flask application factory and entry point for MediFind."""

from flask import Flask
from config import Config


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)

    from routes.auth_routes import auth_bp
    from routes.customer_routes import customer_bp
    from routes.pharmacy_routes import pharmacy_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(pharmacy_bp)

    @app.route("/health")
    def health():
        return {"status": "ok"}, 200

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
