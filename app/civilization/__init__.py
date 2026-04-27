from flask import Blueprint

civilization = Blueprint('civilization', __name__)

from app.civilization import routes
