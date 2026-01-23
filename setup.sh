#!/bin/bash

# PoliSpace Setup Script

echo " PoliSpace - Emergency Response System Setup"
echo "================================================"
echo ""

# Check Python version
python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo " Python version: $python_version"
echo ""

# Check if .env exists
if [ ! -f .env ]; then
 echo " .env file not found. Creating from .env.example..."
 cp .env.example .env
 echo " Please edit .env file with your API keys before continuing."
 echo ""
 read -p "Press enter to continue after updating .env file..."
fi

# Install dependencies
echo " Installing dependencies..."
pip install -r requirements.txt

if [ $? -ne 0 ]; then
 echo " Failed to install dependencies"
 exit 1
fi

echo " Dependencies installed"
echo ""

# Check if Qdrant is accessible
echo " Checking Qdrant connection..."
python3 -c "
import os
from dotenv import load_dotenv
load_dotenv()

from qdrant_client import QdrantClient

try:
 if os.getenv('QDRANT_URL'):
  client = QdrantClient(url=os.getenv('QDRANT_URL'), api_key=os.getenv('QDRANT_API_KEY'))
 else:
  client = QdrantClient(host=os.getenv('QDRANT_HOST', 'localhost'), port=int(os.getenv('QDRANT_PORT', 6333)))
 
 print(' Qdrant connection successful')
except Exception as e:
 print(f' Qdrant connection failed: {e}')
 print(' Make sure Qdrant is running (docker run -p 6333:6333 qdrant/qdrant)')
"

echo ""

# Seed protocols
echo " Seeding initial protocols into Qdrant..."
cd data
python3 seed_protocols.py

if [ $? -eq 0 ]; then
 echo " Protocols seeded successfully"
else
 echo " Protocol seeding failed (continuing anyway)"
fi

cd ..
echo ""

# Setup complete
echo " Setup complete!"
echo ""
echo "To start PoliSpace, run:"
echo " cd ui && streamlit run app.py"
echo ""
echo "Or use the run.sh script:"
echo " ./run.sh"
echo ""
