# Deploy 'Offsite Starter Pavilion' safely across unloaded Realm chunks
scoreboard objectives add offsite_state dummy
tickingarea remove offsite_ta
tickingarea add -1 0 -9 9 0 1 offsite_ta true
scoreboard players set #starter_pavilion_batch offsite_state 0
scoreboard players set #starter_pavilion_wait offsite_state 20
scoreboard players set #starter_pavilion_active offsite_state 1
tellraw @a {"rawtext": [{"text": "[Offsite] Preparing Realm chunks for 'Offsite Starter Pavilion' (327 blocks, 1 batch(es)) at (0, 64, 0)..."}]}
