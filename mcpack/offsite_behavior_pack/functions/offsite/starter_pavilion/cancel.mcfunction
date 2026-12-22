scoreboard players set #starter_pavilion_active offsite_state 0
scoreboard players set #starter_pavilion_wait offsite_state -1
tickingarea remove offsite_ta
tellraw @a {"rawtext": [{"text": "[Offsite] Cancelled deployment for 'Offsite Starter Pavilion' and cleared temporary ticking area."}]}
