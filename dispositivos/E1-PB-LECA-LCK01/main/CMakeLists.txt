idf_component_register(SRCS "main.c" "salida_cerradura.c"
                       INCLUDE_DIRS "."
                       PRIV_REQUIRES nodo_mesh nvs_flash esp_driver_gpio esp_timer app_update)
