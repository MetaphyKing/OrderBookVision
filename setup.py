"""
OrderBookVision - LOB Heatmap Generator & Anomaly Detector
Setup configuration for pip installation.

Built by ATLAS | Logan Smith / Metaphy LLC
"""

from setuptools import setup, find_packages

with open("README.md", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="orderbookvision",
    version="1.0.0",
    author="ATLAS / Logan Smith",
    author_email="logan@metaphy.com",
    description="LOB Heatmap Generator & Manipulation Pattern Detector (FINAI Forensic Suite)",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/DonkRonk17/OrderBookVision",
    license="MIT",
    python_requires=">=3.8",
    py_modules=["orderbookvision"],
    install_requires=[],
    extras_require={
        "heatmap": ["matplotlib>=3.5.0"],
        "dev": ["pytest>=7.0.0"],
    },
    entry_points={
        "console_scripts": [
            "orderbookvision=orderbookvision:main",
        ],
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Environment :: Console",
        "Intended Audience :: Financial and Insurance Industry",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Office/Business :: Financial",
        "Topic :: Scientific/Engineering :: Visualization",
    ],
    keywords="order book LOB heatmap manipulation layering spoofing wash trading FINAI forensic",
)
