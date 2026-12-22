# Offsite Realm chunk-safe deployment tick loop (auto-generated)
execute if score #starter_pavilion_active offsite_state matches 1 if score #starter_pavilion_wait offsite_state matches 1.. run scoreboard players remove #starter_pavilion_wait offsite_state 1
execute if score #starter_pavilion_active offsite_state matches 1 if score #starter_pavilion_wait offsite_state matches 0 if score #starter_pavilion_batch offsite_state matches 0 run function offsite/starter_pavilion/batch_0
