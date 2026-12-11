#!/bin/bash
source .venv/Scripts/activate
flask --app app run --host=0.0.0.0 --port=5000
