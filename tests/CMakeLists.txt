
add_subdirectory(debugger)
add_subdirectory(unit)

# Everything below needs SDL or the emulator binary.
if(HATARI_HOST_TESTS_ONLY)
	return()
endif()

if(ENABLE_LIBRETRO AND HAVE_DLFCN_H)
	add_subdirectory(retro)
endif()

if(UNIX)
	add_test(NAME command-fifo COMMAND
	         ${CMAKE_CURRENT_SOURCE_DIR}/cmdfifo.sh $<TARGET_FILE:${APP_NAME}>)
	add_test(NAME config-file COMMAND
	         ${CMAKE_CURRENT_SOURCE_DIR}/configfile.sh $<TARGET_FILE:${APP_NAME}>)
	add_subdirectory(blitter)
	add_subdirectory(buserror)
	add_subdirectory(cpu)
	add_subdirectory(cycles)
	add_subdirectory(gemdos)
	add_subdirectory(mem_end)
	add_subdirectory(natfeats)
	add_subdirectory(options)
	add_subdirectory(profile)
	add_subdirectory(screen)
	add_subdirectory(serial)
	add_subdirectory(xbios)
endif(UNIX)
