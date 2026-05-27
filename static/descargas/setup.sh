#!/bin/bash

# Script de instalación para Secure The Box en Ubuntu/Debian

# --- Detección de distribución y entorno de escritorio ---
DISTRO="unknown"
DISTRO_VERSION=""
if [ -f /etc/os-release ]; then
    . /etc/os-release
    DISTRO="${ID:-unknown}"
    DISTRO_VERSION="${VERSION_ID:-}"
fi

DE=$(echo "${XDG_CURRENT_DESKTOP:-${DESKTOP_SESSION:-unknown}}" | tr '[:upper:]' '[:lower:]')

echo "Distribución detectada: $DISTRO $DISTRO_VERSION"
echo "Entorno de escritorio detectado: $DE"

# Verificar que es Ubuntu o Debian (o derivados)
case "$DISTRO" in
    ubuntu|debian|linuxmint|pop|kali|raspbian) ;;
    *)
        echo "Advertencia: distribución '$DISTRO' no probada. Continuando de todos modos..."
        ;;
esac

# 1. Actualizar la lista de paquetes
echo "Actualizando la lista de paquetes..."
sudo apt update

# 2. Instalar dependencias del sistema
echo "Instalando dependencias del sistema..."

# docker-buildx no está disponible en todas las versiones/repos de Debian
BASE_PKGS="python3-tk python3-venv git openssh-server nano docker.io"
if apt-cache show docker-buildx &>/dev/null 2>&1; then
    BASE_PKGS="$BASE_PKGS docker-buildx"
fi
sudo apt install -y $BASE_PKGS

# Identificar al usuario real (incluso si se usa sudo) y configurar permisos de Docker
TARGET_USER=${SUDO_USER:-$USER}
echo "Configurando permisos de Docker para el usuario: $TARGET_USER..."

# A) Permiso permanente (se aplicará de forma natural en los próximos reinicios)
sudo usermod -aG docker "$TARGET_USER"

# B) Iniciar Docker por si acaba de ser instalado
sudo systemctl enable --now docker

# C) TRUCO INMEDIATO: Dar permisos al usuario sobre el socket actual sin cerrar sesión
echo "Aplicando permisos de sesión inmediatos..."
sudo setfacl -m user:"$TARGET_USER":rw /var/run/docker.sock

# 3. Clonar o actualizar el repositorio de GitHub
REPO_DIR="secure-the-box"
REPO_URL="https://github.com/ikermoro28/secure-the-box.git"

if [ -d "$REPO_DIR" ]; then
    echo "El repositorio '$REPO_DIR' ya existe. Actualizando con git pull..."
    cd "$REPO_DIR"
    git pull
else
    echo "Clonando el repositorio '$REPO_DIR'..."
    git clone "$REPO_URL"
    if [ ! -d "$REPO_DIR" ]; then
        echo "Error: No se pudo clonar el repositorio. Saliendo."
        exit 1
    fi
    cd "$REPO_DIR"
fi

# 4. Crear un entorno virtual de Python
echo "Creando un entorno virtual de Python..."
python3 -m venv venv

# 5. Activar el entorno virtual
echo "Activando el entorno virtual..."
source venv/bin/activate

# 6. Instalar dependencias de Python
echo "Instalando dependencias de Python desde requirements.txt..."
pip install -r requirements.txt

# 7. Crear el acceso directo (.desktop) según la distribución y el entorno de escritorio
APP_DIR=$(pwd)

# En Ubuntu: instalar a nivel de sistema (/usr/share/applications) para todos los usuarios
# En el resto: instalar solo para el usuario actual (~/.local/share/applications)
if [[ "$DISTRO" == "ubuntu" ]]; then
    DESKTOP_DIR="/usr/share/applications"
    DESKTOP_FILE="$DESKTOP_DIR/secure-the-box.desktop"
    echo "Instalando lanzador a nivel de sistema (todos los usuarios)..."
else
    DESKTOP_DIR="$HOME/.local/share/applications"
    DESKTOP_FILE="$DESKTOP_DIR/secure-the-box.desktop"
    mkdir -p "$DESKTOP_DIR"
    echo "Instalando lanzador solo para el usuario actual..."
fi

echo "Creando lanzador de escritorio..."
sudo tee "$DESKTOP_FILE" > /dev/null <<EOF
[Desktop Entry]
Version=1.0
Name=Secure The Box
Comment=Defensive CTF Trainer
Exec=$APP_DIR/venv/bin/python $APP_DIR/app.py
Path=$APP_DIR
Icon=$APP_DIR/logo.png
Terminal=false
Type=Application
Categories=Education;Utility;
EOF

sudo chmod 644 "$DESKTOP_FILE"

# --- Activación del lanzador según entorno ---

# GNOME (Ubuntu 22.04+ y Debian con GNOME): marcar como trusted
if [[ "$DE" == *"gnome"* ]] || [[ "$DE" == *"ubuntu"* ]]; then
    if command -v gio &>/dev/null; then
        gio set "$DESKTOP_FILE" metadata::trusted true
        echo "Lanzador marcado como trusted (GNOME)."
    elif command -v dbus-launch &>/dev/null; then
        # Fallback si gio no está disponible pero hay dbus
        dbus-launch gio set "$DESKTOP_FILE" metadata::trusted true 2>/dev/null || true
    fi
fi

# KDE Plasma (Debian/Ubuntu con KDE)
if [[ "$DE" == *"kde"* ]] || [[ "$DE" == *"plasma"* ]]; then
    # En KDE el .desktop funciona directamente;
    # se fuerza la actualización de la caché de aplicaciones si está disponible
    if command -v kbuildsycoca5 &>/dev/null; then
        kbuildsycoca5 --noincremental 2>/dev/null || true
    elif command -v kbuildsycoca6 &>/dev/null; then
        kbuildsycoca6 --noincremental 2>/dev/null || true
    fi
    echo "Caché de aplicaciones KDE actualizada."
fi

# XFCE (común en Debian)
if [[ "$DE" == *"xfce"* ]]; then
    if command -v xdg-desktop-menu &>/dev/null; then
        xdg-desktop-menu install --novendor "$DESKTOP_FILE" 2>/dev/null || true
        echo "Lanzador registrado en el menú XFCE."
    fi
fi

# Actualizar la base de datos de aplicaciones (funciona en todos los entornos)
if command -v update-desktop-database &>/dev/null; then
    sudo update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi

echo "Lanzador creado con éxito en: $DESKTOP_FILE"

# En Ubuntu también copiar al escritorio si existe, para mayor visibilidad
DESKTOP_HOME="$HOME/Desktop"
if [ ! -d "$DESKTOP_HOME" ]; then
    DESKTOP_HOME="$HOME/Escritorio"
fi
if [ -d "$DESKTOP_HOME" ]; then
    cp "$DESKTOP_FILE" "$DESKTOP_HOME/secure-the-box.desktop"
    chmod +x "$DESKTOP_HOME/secure-the-box.desktop"
    if command -v gio &>/dev/null; then
        gio set "$DESKTOP_HOME/secure-the-box.desktop" metadata::trusted true 2>/dev/null || true
    fi
    echo "Icono copiado también al escritorio: $DESKTOP_HOME"
fi

# 8. Mensajes finales
echo -e "\nInstalación completada con éxito."
case "$DISTRO" in
    ubuntu)
        echo "Busca 'Secure The Box' en el menú de aplicaciones de Ubuntu para lanzarla (disponible para todos los usuarios)."
        ;;
    debian)
        echo "Busca 'Secure The Box' en el menú de aplicaciones ($DE)."
        echo "Si no aparece de inmediato, cierra sesión y vuelve a entrar."
        ;;
    *)
        echo "Busca 'Secure The Box' en el menú de aplicaciones."
        ;;
esac
echo -e "\nSi prefieres ejecutarla manualmente por terminal, navega al directorio del proyecto ($REPO_DIR) y ejecuta:"
echo "  source venv/bin/activate"
echo "  python3 app.py"
