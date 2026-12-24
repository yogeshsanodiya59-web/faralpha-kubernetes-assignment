from flask import Flask, request, jsonify  # Import necessary modules from Flask
from pymongo import MongoClient  # Import MongoClient to interact with MongoDB
from datetime import datetime  # Import datetime to get the current time
from urllib.parse import quote_plus  # Safely encode special characters in credentials
import os  # Import os to access environment variables

# Initialize the Flask application
app = Flask(__name__)


def build_mongodb_uri():
    """
    Build the MongoDB connection URI from environment variables.
    Priority:
      1. If MONGODB_URI is explicitly provided, use it directly.
      2. If MongoDB credentials (MONGO_INITDB_ROOT_USERNAME / PASSWORD) are set,
         build an authenticated URI for Kubernetes / Docker deployments.
      3. Otherwise, fall back to the local unauthenticated MongoDB instance (Part 1).
    """
    explicit_uri = os.environ.get("MONGODB_URI")
    if explicit_uri:
        return explicit_uri

    username = os.environ.get("MONGO_INITDB_ROOT_USERNAME")
    password = os.environ.get("MONGO_INITDB_ROOT_PASSWORD")
    host = os.environ.get("MONGO_HOST", "localhost")
    port = os.environ.get("MONGO_PORT", "27017")
    auth_source = os.environ.get("MONGO_AUTH_SOURCE", "admin")

    if username and password:
        encoded_user = quote_plus(username)
        encoded_pass = quote_plus(password)
        return f"mongodb://{encoded_user}:{encoded_pass}@{host}:{port}/?authSource={auth_source}"

    return f"mongodb://{host}:{port}/"


# Set up the MongoDB client
mongodb_uri = build_mongodb_uri()
client = MongoClient(mongodb_uri)

# Connect to the database (defaults to 'flask_db')
db_name = os.environ.get("MONGO_DB", "flask_db")
db = client[db_name]

# Connect to the collection named 'data' within the database
collection = db.data


# Define the route for the root URL
@app.route('/')
def index():
    # Return a welcome message with the current time
    return f"Welcome to the Flask app! The current time is: {datetime.now()}"


# Define the route for the '/data' endpoint
# This endpoint supports both GET and POST methods
@app.route('/data', methods=['GET', 'POST'])
def data():
    if request.method == 'POST':
        # If the request method is POST, get the JSON data from the request
        payload = request.get_json(silent=True)
        if not payload:
            return jsonify({"error": "Invalid or missing JSON payload"}), 400
        # Insert the data into the 'data' collection in MongoDB
        collection.insert_one(payload)
        # Return a success message with status code 201 (Created)
        return jsonify({"status": "Data inserted"}), 201
    elif request.method == 'GET':
        # If the request method is GET, retrieve all documents from the 'data' collection
        # Convert the documents to a list, excluding the '_id' field
        documents = list(collection.find({}, {"_id": 0}))
        # Return the data as a JSON response with status code 200 (OK)
        return jsonify(documents), 200


# Run the Flask application
# The application will listen on all available IP addresses (0.0.0.0) and port 5000
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
