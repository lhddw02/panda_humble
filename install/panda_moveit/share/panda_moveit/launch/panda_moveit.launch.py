import os
import xacro
from pathlib import Path
from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription
from launch.actions import RegisterEventHandler, SetEnvironmentVariable
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
from launch.conditions import IfCondition, UnlessCondition
from moveit_configs_utils import MoveItConfigsBuilder

def generate_launch_description():
    robot_name_in_model = 'panda'
    package_name = 'panda_description'
    urdf_name = "panda_description_gazebo.xacro"

    robot_description_path = os.path.join(
        get_package_share_directory('robot_description'))
    
    arm_robot_sim_path = os.path.join(
        get_package_share_directory('panda_moveit'))
    

    # gazebo world file
    world_file = os.path.join(
        get_package_share_directory('panda_gazebo'),
        'worlds',
        'test_world.world'
    )

    # Set gazebo sim resource path
    # gazebo_resource_path = SetEnvironmentVariable(
    #     name='GZ_SIM_RESOURCE_PATH',
    #     value=[
    #         os.path.join(arm_robot_sim_path, 'worlds'), ':' +
    #         str(Path(robot_description_path).parent.resolve())
    #         ]
    #     )

    # arguments = LaunchDescription([
    #             DeclareLaunchArgument('world', default_value='arm_on_the_table',
    #                       description='Gz sim World'),
    #        ]
    # )

    gazebo = ExecuteProcess(
        cmd=['gazebo', '--verbose','-s', 'libgazebo_ros_init.so', '-s', 'libgazebo_ros_factory.so', world_file],
        output='screen',
        
    )

    pkg_share = get_package_share_directory(package_name)
    urdf_model_path = os.path.join(pkg_share, f'urdf/{urdf_name}')
    xacro_file = urdf_model_path
    doc = xacro.parse(open(xacro_file))
    xacro.process_doc(doc)
    panda_desc = doc.toxml()
    params = {'robot_description': panda_desc}
    # xacro_file = os.path.join(arm_robot_sim_path,
    #                           'config',
    #                           'panda.urdf.xacro')

    # doc = xacro.process_file(xacro_file, mappings={'use_sim' : 'true'})

    # robot_desc = doc.toprettyxml(indent='  ')
    
    # Launch the robot, 通过robot_description话题进行模型内容获取从而在gazebo中生成模型
    gazebo_spawn_entity_cmd = Node(
        package='gazebo_ros', 
        executable='spawn_entity.py',
        arguments=[
            '-entity', robot_name_in_model,  
            '-topic', 'robot_description',
            '-x', '0.0', 
            '-y', '0.0', 
            '-z', '0.0'], 
        output='screen')
    
    # gz_spawn_entity = Node(
    #     package='ros_gz_sim',
    #     executable='create',
    #     output='screen',
    #     arguments=['-string', robot_desc,
    #                '-x', '0.05',
    #                '-y', '0.0',
    #                '-z', '1.02',
    #                '-R', '0.0',
    #                '-P', '0.0',
    #                '-Y', '0.0',
    #                '-name', 'arm_robot',
    #                '-allow_renaming', 'false'],
    # )

    moveit_config = (
        MoveItConfigsBuilder(robot_name="panda")
        .robot_description(file_path="config/panda.urdf.xacro")
        .robot_description_semantic(file_path="config/panda.srdf")
        .trajectory_execution(file_path="config/gripper_moveit_controllers.yaml")
        .moveit_cpp(arm_robot_sim_path + "/config/controller_setting.yaml")
        .to_moveit_configs()
    )
    #.joint_limits(file_path="config/joint_limits.yaml")
    #.robot_description_kinematics(file_path="config/kinematics.yaml")

    moveit_py_node = Node(
        name="moveit_py",
        package="panda_moveit",
        executable="arm_control_from_UI.py",
        output="both",
        parameters=[moveit_config.to_dict(),
                    {"use_sim_time": True},
                    ],
    )

    rviz_config_file = os.path.join(
        get_package_share_directory("panda_moveit"),
        "config",
        "motion_planning.rviz",
    )

    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        output="screen",
        arguments=["-d", rviz_config_file],
        parameters=[
            moveit_config.robot_description,
            moveit_config.robot_description_semantic,
            {"use_sim_time": True},
        ],
    )

    static_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="static_transform_publisher",
        output="log",
        arguments=["--frame-id", "world", "--child-frame-id", "panda_link0"],
        parameters=[{"use_sim_time": True},],
    )

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="log",
        parameters=[moveit_config.robot_description,
                    {"use_sim_time": True},
                    ],
    )

    # Bridge
    bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        arguments=['/image_raw@sensor_msgs/msg/Image@gz.msgs.Image'], 
        output='screen'
    )

    load_controllers = []
    for controller in [
        "panda_arm_controller",
        "panda_hand_controller",
        "joint_state_broadcaster",
    ]:
        load_controllers += [
            ExecuteProcess(
                cmd=["ros2 run controller_manager spawner {}".format(controller)],
                shell=True,
                output="log",
            )
        ]

    return LaunchDescription(
        [
            gazebo,
            gazebo_spawn_entity_cmd,
            moveit_py_node,
            robot_state_publisher,
            bridge,
            rviz_node,
            static_tf,
        ]
        + load_controllers
    )
