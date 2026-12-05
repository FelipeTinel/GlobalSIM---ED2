from flask import Flask
import app.models.country as country_module

from app.routes.home import home_bp
from app.routes.admin import admin_bp
from app.routes.client import clients_bp
from app.routes.connection import connections_bp

app = Flask(__name__, template_folder='app/templates', static_folder='app/static')

app.register_blueprint(home_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(clients_bp)
app.register_blueprint(connections_bp)

if __name__ == "__main__":
    app.run(debug=True)

