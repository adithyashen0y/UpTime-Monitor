#!/bin/bash
# EC2 user data: runs once as root on first boot (Ubuntu 24.04)
apt-get update
apt-get install -y docker.io docker-compose-v2 git
snap install aws-cli --classic
usermod -aG docker ubuntu
git clone https://github.com/adithyashen0y/UpTime-Monitor.git /home/ubuntu/UpTime-Monitor
chown -R ubuntu:ubuntu /home/ubuntu/UpTime-Monitor
cd /home/ubuntu/UpTime-Monitor && docker compose up -d --build
