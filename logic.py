def evaluate(target, value):
    if value <= target:
        return "GREEN"
    elif value <= target * 1.1:
        return "AMBER"
    return "RED"
