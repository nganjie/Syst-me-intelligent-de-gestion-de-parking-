# Permet d'importer le paquet `app` quel que soit le dossier d'où pytest est lancé.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
