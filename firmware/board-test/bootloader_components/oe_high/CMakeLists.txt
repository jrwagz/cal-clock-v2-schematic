# SPDX-License-Identifier: CERN-OHL-P-2.0
idf_component_register(SRCS "oe_high.c" INCLUDE_DIRS "../../src" REQUIRES soc)
# The linker keeps the hook, which bootloader_start.c calls only if it exists
idf_component_get_property(main_lib ${COMPONENT_NAME} COMPONENT_LIB)
target_link_libraries(${main_lib} INTERFACE "-u bootloader_before_init")
# platformio.ini's build flags do not come here. The name of the environment is in the path; prove.py looks into the finished bootloader
if(CMAKE_BINARY_DIR MATCHES "/matrixportal(_bench)?/")
    string(TOUPPER "MATRIXPORTAL${CMAKE_MATCH_1}" board)
    target_compile_definitions(${main_lib} PRIVATE ${board})
endif()
