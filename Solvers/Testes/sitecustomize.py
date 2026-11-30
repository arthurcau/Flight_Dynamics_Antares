"""Propague a guarda offline somente aos intérpretes iniciados pela verificação."""
import os

if os.environ.get("ANTARES_TEST_OFFLINE") == "1":
    from verificar import block_remote_network

    block_remote_network()
