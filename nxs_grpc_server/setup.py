from setuptools import setup, find_packages
import os
from glob import glob

package_name = 'nxs_grpc_server'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'),
            glob('launch/*.py')),
    ],
    install_requires=['setuptools', 'grpcio', 'protobuf'],
    zip_safe=True,
    maintainer='User',
    maintainer_email='user@example.com',
    description='NXS gRPC motion server for ROS2 Jazzy',
    license='MIT',
    entry_points={
        'console_scripts': [
            'machine_control_server = nxs_grpc_server.machine_control_server:main',
        ],
    },
)
