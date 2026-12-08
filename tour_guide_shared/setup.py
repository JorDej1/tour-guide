from glob import glob

from setuptools import find_packages, setup

package_name = 'tour_guide_shared'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='jdawgg',
    maintainer_email='Jordan.DeJarnett@ou.edu',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'stop_manager = tour_guide_shared.stop_manager:main',
            'sim_battery = tour_guide_shared.sim_battery:main',
            'energy_model = tour_guide_shared.energy_model:main',
            'tour_planner = tour_guide_shared.tour_planner:main',
        ],
    },
)