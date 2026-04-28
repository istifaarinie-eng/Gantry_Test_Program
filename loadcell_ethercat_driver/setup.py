from setuptools import setup, find_packages
import os
from glob import glob

package_name = "loadcell_ethercat_driver"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        # ament resource index marker
        ("share/ament_index/resource_index/packages",
         ["resource/" + package_name]),
        # package.xml
        ("share/" + package_name, ["package.xml"]),
        # launch files
        (os.path.join("share", package_name, "launch"),
         glob("launch/*.launch.py")),
        # config files
        (os.path.join("share", package_name, "config"),
         glob("config/*.yaml")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="user",
    maintainer_email="user@example.com",
    description="ROS 2 EtherCAT driver for the LinkHou FT Sensor",
    license="Apache-2.0",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "linkhou_ft_node = loadcell_ethercat_driver.linkhou_ft_node:main",
        ],
    },
)
