from flask import Blueprint

fee = Blueprint('fee', __name__)

from app.fee import routes
