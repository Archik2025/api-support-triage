"""Trusted certificates for https. Some Python installs, such as python.org on a Mac, come with none."""
import ssl

import certifi


def context() -> ssl.SSLContext:
    c = ssl.create_default_context()  # Keeps a company's own certificates, if the computer has them.
    c.load_verify_locations(certifi.where())
    return c
