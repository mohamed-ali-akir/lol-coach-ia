"""API web locale du coach, consommée par l'onglet « Coach » de LoL Companion."""

# Noms et adresses de ce PC : l'API n'écoute et ne répond que sur eux par défaut. Ici, sans
# dépendance, pour que `server.py` les lise sans charger FastAPI.
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
