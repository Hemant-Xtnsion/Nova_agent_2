#!/bin/bash
# Simple script to view agent logs in real-time

echo "=== Nova Agent Logs (live) ==="
echo "Press Ctrl+C to stop"
echo ""
tail -f backend/agent.log


