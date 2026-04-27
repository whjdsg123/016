from flask import Blueprint

dormitory = Blueprint('dormitory', __name__)

from app.dormitory import routes
