# Offsite batch 1/1
structure load offsite:starter_pavilion_0_0_0 -1 64 -9 0_degrees none false true true
tickingarea remove offsite_ta
scoreboard players set #starter_pavilion_active offsite_state 0
scoreboard players set #starter_pavilion_wait offsite_state -1
tellraw @a {"rawtext": [{"text": "[Offsite] Completed 'Offsite Starter Pavilion' (327 blocks across 1 tile(s)) at (0, 64, 0)!"}]}
