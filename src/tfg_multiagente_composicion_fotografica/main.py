#!/usr/bin/env python
from tfg_multiagente_composicion_fotografica.crew import TfgMultiagenteComposicionFotografica


def run():
    """
    Run the crew.
    """
    inputs = {}

    try:
        TfgMultiagenteComposicionFotografica().crew().kickoff(inputs=inputs)
    except Exception as e:
        raise Exception(f"An error occurred while running the crew: {e}")
