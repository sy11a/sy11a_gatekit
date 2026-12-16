import pickle


def load(blob: bytes) -> object:
    return pickle.loads(blob)
