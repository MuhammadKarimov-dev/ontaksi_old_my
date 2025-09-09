# /var/www/backend/ontaksi-clone/gunicorn_config.py

# Number of Gunicorn workers (usually 2 * CPU_COUNT + 1)
workers = 3 # Adjust based on your server's CPU cores

# The socket to bind to
# Nginx expects Gunicorn to listen on 127.0.0.1:8001
bind = "127.0.0.1:8681"

# Logging
accesslog = "/var/log/gunicorn/ontaksi-clone-access.log"
errorlog = "/var/log/gunicorn/ontaksi-clone-error.log"
loglevel = "info"

# Timeout for workers (in seconds)
timeout = 120 # Increase if you have long-running requests

# User and Group (optional, but good practice if not using root in systemd)
# user = "www-data" # Or the user Gunicorn runs as
# group = "www-data" # Or the group Gunicorn runs as
