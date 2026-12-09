USER_CONFIG_DICT: dict = {
    "inputs": {
        "wasted_milk": 20,
        "energy_reserve": 15.0,
    },
    "costs": {
        "volume_reduction": {
            "n_input_milk": 2,
            "energy_cost": 1.0,
        },
        "animal_feed_prep": {
            "n_input_milk": 1,
            "energy_cost": 1.0,
        },
        "land_app": {
            "n_input_milk": 1,
            "energy_cost": 1.0,
        },
        "fat_recovery": {
            "n_input_milk": 3,
            "energy_cost": 5.0,
            "f_k": {
                "c0": 2.0,
                "c1": 1.0,
            },
        },
    },
    "capacities": {
        "wastewater": 5,
        "direct_discharge": 2,
        "animal_feed_diversion": 4,
        "land_agronomic_application": 4,
        "industrial_fat_recovery": 3,
    },
    "sink_weights": {
        "industrial_fat": 5.0,
        "animal_feed": 4.0,
        "land_applied": 3.0,
        "wastewater": -1.5,
        "direct_discharge": -4.0,
        "wasted_milk": -0.25,
        "concentrated_waste": -0.1
    },
}
