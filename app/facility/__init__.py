from flask import Blueprint

facility = Blueprint('facility', __name__)

from app.facility import routes
