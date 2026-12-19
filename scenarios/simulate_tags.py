#!/usr/bin/env python3
"""
Simulated tag movement generator for UWB positioning system.
Generates realistic movement data for two tags representing participants in a room.
"""

import json
import math
import time
import random

def generate_smooth_movement(start_x, start_y, end_x, end_y, duration_s=15, sample_rate=20):
    """
    Generate smooth movement coordinates with natural acceleration/deceleration.
    
    Args:
        start_x (float): Starting X coordinate
        start_y (float): Starting Y coordinate  
        end_x (float): Ending X coordinate
        end_y (float): Ending Y coordinate
        duration_s (int): Duration in seconds
        sample_rate (int): Samples per second
    
    Returns:
        list: List of coordinate dictionaries with timestamps
    """
    # Calculate total steps
    total_steps = int(duration_s * sample_rate)
    
    # Calculate step sizes
    dx = (end_x - start_x) / total_steps
    dy = (end_y - start_y) / total_steps
    
    # Generate coordinates with smooth movement
    coordinates = []
    for i in range(total_steps):
        t = i / total_steps  # Normalized time from 0 to 1
        
        # Use smooth interpolation (ease-in-out)
        eased_t = 0.5 * (1 - math.cos(math.pi * t))
        
        x = start_x + dx * i
        y = start_y + dy * i
        
        # Add some random noise for realism (±0.1 meters)
        noise_x = (random.random() - 0.5) * 0.2
        noise_y = (random.random() - 0.5) * 0.2
        
        coordinates.append({
            'timestamp': time.time() + i * (1.0 / sample_rate),
            'x': round(x + noise_x, 3),
            'y': round(y + noise_y, 3)
        })
    
    return coordinates

def generate_interaction_scenario():
    """Generate a scenario that simulates two people walking and interacting in the room"""
    # Room dimensions: width=8.0m, depth=6.0m
    scenario = {
        "scenario_name": "participant_interaction",
        "duration_seconds": 15,
        "description": "Two participants walking in room, with interaction points",
        "tags": {
            "tag_0": [],  # Participant 1 (left side)
            "tag_1": []   # Participant 2 (right side)
        }
    }
    
    # Define key points in the room
    room_width = 8.0
    room_depth = 6.0
    
    # Participant 1 starts at bottom-left, moves to center, then to top-right
    # Participant 2 starts at bottom-right, moves to center, then to top-left
    tag_0_points = [
        (0.5, 0.5),   # Start at bottom-left
        (3.0, 1.5),   # Move toward center
        (4.0, 3.0),   # Reach center
        (5.0, 4.5),   # Move toward top-right
        (7.5, 5.5)    # End at top-right
    ]
    
    tag_1_points = [
        (7.5, 0.5),   # Start at bottom-right
        (5.0, 1.5),   # Move toward center
        (4.0, 3.0),   # Reach center
        (3.0, 4.5),   # Move toward top-left
        (0.5, 5.5)    # End at top-left
    ]
    
    # Generate smooth movement between points for both tags
    tag_0_coords = []
    tag_1_coords = []
    
    # Create segments between key points for each participant
    for i in range(len(tag_0_points) - 1):
        start_x, start_y = tag_0_points[i]
        end_x, end_y = tag_0_points[i + 1]
        coords = generate_smooth_movement(start_x, start_y, end_x, end_y, duration_s=3, sample_rate=20)
        tag_0_coords.extend(coords)
        
        # Add interaction point where they meet in the center
        if i == 1:  # When they reach center
            # Add some back-and-forth movement around the center area for interaction
            center_x, center_y = 4.0, 3.0
            for j in range(10):  # 10 samples of interaction
                t = j / 10.0
                x = center_x + (random.random() - 0.5) * 0.8  # ±0.4m around center
                y = center_y + (random.random() - 0.5) * 0.8
                tag_0_coords.append({
                    'timestamp': time.time() + len(tag_0_coords) * (1.0 / 20),
                    'x': round(x, 3),
                    'y': round(y, 3)
                })
    
    # Same for tag 1
    for i in range(len(tag_1_points) - 1):
        start_x, start_y = tag_1_points[i]
        end_x, end_y = tag_1_points[i + 1]
        coords = generate_smooth_movement(start_x, start_y, end_x, end_y, duration_s=3, sample_rate=20)
        tag_1_coords.extend(coords)
    
    scenario["tags"]["tag_0"] = tag_0_coords
    scenario["tags"]["tag_1"] = tag_1_coords
    
    return scenario

def generate_walking_scenario():
    """Generate a scenario with two participants walking in the room"""
    # Room dimensions: width=8.0m, depth=6.0m
    scenario = {
        "scenario_name": "walking_pattern",
        "duration_seconds": 15,
        "description": "Two participants walking in parallel paths",
        "tags": {
            "tag_0": [],  # Participant 1 (top path)
            "tag_1": []   # Participant 2 (bottom path)
        }
    }
    
    # Define parallel walking paths
    tag_0_coords = generate_smooth_movement(0.5, 5.0, 7.5, 5.0, duration_s=15, sample_rate=20)  # Top path
    tag_1_coords = generate_smooth_movement(0.5, 1.0, 7.5, 1.0, duration_s=15, sample_rate=20)  # Bottom path
    
    scenario["tags"]["tag_0"] = tag_0_coords
    scenario["tags"]["tag_1"] = tag_1_coords
    
    return scenario

def generate_approach_scenario():
    """Generate a scenario with two participants approaching each other"""
    scenario = {
        "scenario_name": "approaching",
        "duration_seconds": 15,
        "description": "Participants start at opposite ends and approach each other",
        "tags": {
            "tag_0": [],  # Participant 1 (start left)
            "tag_1": []   # Participant 2 (start right)
        }
    }
    
    # Start from opposite corners and move toward center
    tag_0_coords = generate_smooth_movement(0.5, 0.5, 4.0, 3.0, duration_s=7, sample_rate=20)  # Move toward center
    tag_1_coords = generate_smooth_movement(7.5, 5.5, 4.0, 3.0, duration_s=7, sample_rate=20)  # Move toward center
    
    # Add some interaction in the middle
    for i in range(20):  # 20 samples of close proximity
        t = i / 20.0
        x = 4.0 + (random.random() - 0.5) * 0.6  # ±0.3m around center
        y = 3.0 + (random.random() - 0.5) * 0.6
        tag_0_coords.append({
            'timestamp': time.time() + len(tag_0_coords) * (1.0 / 20),
            'x': round(x, 3),
            'y': round(y, 3)
        })
        tag_1_coords.append({
            'timestamp': time.time() + len(tag_1_coords) * (1.0 / 20),
            'x': round(x, 3),
            'y': round(y, 3)
        })
    
    # Continue moving past each other
    tag_0_coords.extend(generate_smooth_movement(4.0, 3.0, 7.5, 5.5, duration_s=3, sample_rate=20))
    tag_1_coords.extend(generate_smooth_movement(4.0, 3.0, 0.5, 0.5, duration_s=3, sample_rate=20))
    
    scenario["tags"]["tag_0"] = tag_0_coords
    scenario["tags"]["tag_1"] = tag_1_coords
    
    return scenario

def save_scenario(scenario, filename):
    """Save scenario to JSON file"""
    with open(filename, 'w') as f:
        json.dump(scenario, f, indent=2)
    print(f"Saved scenario to {filename}")

if __name__ == "__main__":
    # Generate different scenarios
    scenario1 = generate_interaction_scenario()
    save_scenario(scenario1, "scenarios/interaction_scenario.json")
    
    scenario2 = generate_walking_scenario() 
    save_scenario(scenario2, "scenarios/walking_scenario.json")
    
    scenario3 = generate_approach_scenario()
    save_scenario(scenario3, "scenarios/approach_scenario.json")
    
    print("Generated 3 realistic scenarios for tag movement simulation")