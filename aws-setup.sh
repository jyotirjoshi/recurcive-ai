#!/bin/bash
# ReconcileAI AWS EC2 (g4dn.xlarge) Initialization Script
# Run this script on a fresh Ubuntu 22.04 LTS instance to deploy the system with GPU-accelerated local AI (Ollama).

set -e

echo "🚀 Starting ReconcileAI AWS Deployment setup..."

# 1. Update system & install dependencies
echo "📦 Updating system packages..."
sudo apt-get update -y && sudo apt-get upgrade -y
sudo apt-get install -y apt-transport-https ca-certificates curl software-properties-common git

# 2. Install NVIDIA Drivers (Required for Ollama GPU acceleration on g4dn instances)
echo "🎮 Installing NVIDIA drivers (This might take a few minutes)..."
sudo add-apt-repository -y ppa:graphics-drivers/ppa
sudo apt-get update -y
sudo apt-get install -y nvidia-driver-535 nvidia-utils-535

# 3. Install Docker & Docker Compose
echo "🐳 Installing Docker..."
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update -y
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo systemctl enable docker
sudo systemctl start docker

# Add current user to docker group to run without sudo
sudo usermod -aG docker $USER

# 4. Install NVIDIA Container Toolkit (allows Docker to access the GPU)
echo "🔧 Configuring Docker to use NVIDIA GPU..."
distribution=$(. /etc/os-release;echo $ID$VERSION_ID) \
      && curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg \
      && curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
            sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
            sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update -y
sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker

# 5. Clone repository and start (Placeholder for actual repo logic)
echo "✅ Infrastructure configured!"
echo "To deploy ReconcileAI, run the following commands once you've logged back in (to apply docker group permissions):"
echo ""
echo "  git clone <YOUR_REPOSITORY_URL> reconcileai"
echo "  cd reconcileai"
echo "  cp .env.example .env"
echo "  nano .env # (Add your API keys)"
echo "  docker compose up -d --build"
echo ""
echo "⚠️ IMPORTANT: You MUST reboot the instance now for the NVIDIA drivers to take effect!"
echo "Run: sudo reboot"
