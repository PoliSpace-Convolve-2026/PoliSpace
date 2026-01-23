#!/bin/bash

# PoliSpace Run Script

echo " Starting PoliSpace Emergency Response System..."
echo ""

# Check if .env exists
if [ ! -f .env ]; then
 echo " .env file not found. Please run setup.sh first."
 exit 1
fi

# Start Streamlit
cd ui
streamlit run app.py
