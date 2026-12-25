"""Package metadata for Ominis-OSINT Identity Verification Engine.

MIT licensed. Maintained by AnonCatalyst with the WinterGate Intelligence
Collective. https://wintergate.org
"""

from pathlib import Path

from setuptools import find_packages, setup

HERE = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
README = (HERE / "README.md").read_text(encoding="utf-8")

setup(
    name="ominis-osint-suite",
    version="1.6.3",
    packages=find_packages(include=["ominis_src", "ominis_src.*",
                                  "ominis_engine", "ominis_engine.*"]),
    package_data={"ominis_src": ["*.json", "*.txt"]},
    py_modules=["ominis"],
    python_requires=">=3.10",
    # Pinned to the versions exercised by the offline test lane so PyPI and
    # SBOM consumers see explicit, reproducible component versions.
    install_requires=[
        "beautifulsoup4==4.15.0",
        "colorama==0.4.6",
        "httpx[http2,socks]==0.29.0",
        "aiohttp==3.14.5",
        "urllib3==2.8.1",
        # 0.36.0 dropped Python 3.10, so keep the last 3.10-compatible release
        # there and use the current line everywhere else.
        "validators==0.35.0; python_version < '3.11'",
        "validators==0.36.0; python_version >= '3.11'",
    ],
    extras_require={
        "test": [
            "pytest==9.2.0",
            "pytest-asyncio==1.5.0",
            "trustme==1.2.1",
            "build==1.6.1",
            "setuptools==84.2.1",
            "wheel==0.48.0",
        ],
        "workstation": [
            "PySide6==6.12.1; sys_platform == 'win32'",
        ],
    },
    entry_points={
        "console_scripts": [
            "ominis=ominis_src.cli:main",
        ],
    },
    include_package_data=True,
    description="Ominis OSINT Identity Verification Engine: discover online "
                "mentions, verify usernames and profiles across thousands of "
                "sources, inspect page evidence and build investigation cases.",
    long_description=README,
    long_description_content_type="text/markdown",
    author="AnonCatalyst",
    author_email="hard2find.co.01@gmail.com",
    url="https://github.com/AnonCatalyst/Ominis-OSINT",
    project_urls={
        "Homepage": "https://wintergate.org",
        "Source": "https://github.com/AnonCatalyst/Ominis-OSINT",
        "Bug Tracker": "https://github.com/AnonCatalyst/Ominis-OSINT/issues",
        "Changelog": "https://github.com/AnonCatalyst/Ominis-OSINT/releases",
        "Documentation": "https://github.com/AnonCatalyst/Ominis-OSINT/tree/main/docs",
        "Security Policy": "https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/legal/SECURITY.md",
    },
    license="MIT",
    license_files=["LICENSE", "docs/legal/TRADEMARKS.md", "docs/legal/THIRD_PARTY_LICENSES.md"],
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Environment :: Console",
        "Intended Audience :: Information Technology",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Security",
        "Topic :: Internet :: WWW/HTTP",
    ],
    keywords="osint identity verification reconnaissance search username privacy",
)
