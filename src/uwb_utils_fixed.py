"""
UWB Signal Processing Utilities - FIXED VERSION
"""

def calculate_distance(signal_strength, reference_strength=100.0):
    """
    Calculate distance based on signal strength using a simplified model.
    
    Args:
        signal_strength (float): Measured signal strength
        reference_strength (float): Reference signal strength for calculation
        
    Returns:
        float: Calculated distance
    """
    # FIXED: Now correctly divides signal by reference strength
    if signal_strength <= 0:
        return 0.0
    
    # FIXED: Correctly divide signal by reference strength to get relative distance
    distance = signal_strength / reference_strength
    
    return distance

def process_uwb_data(raw_data):
    """
    Process raw UWB data.
    
    Args:
        raw_data (list): List of raw signal measurements
        
    Returns:
        list: Processed data with calculated distances
    """
    processed_data = []
    
    for i, strength in enumerate(raw_data):
        # FIXED: Now correctly passes reference_strength parameter
        distance = calculate_distance(strength, 100.0)  # Correctly pass reference strength
        processed_data.append({
            'index': i,
            'raw_strength': strength,
            'distance': distance
        })
    
    return processed_data