#include "Scripts.h"
#include "Log.h"
#include <string>
#ifdef _WIN32
#include <process.h>
#else
#include <spawn.h>
#include <sys/wait.h>
extern char** environ;
#endif

namespace
{
// No shell in between: the folder is named after the save, which can contain anything.
int runScript(const std::string& script, const std::string& modFolder)
{
#ifdef _WIN32
	const auto quotedFolder = "\"" + modFolder + "\"";
	return static_cast<int>(_spawnlp(_P_WAIT, "python", "python", "-I", script.c_str(), quotedFolder.c_str(), nullptr));
#else
	std::string arguments[] = {"python3", "-I", script, modFolder};
	char* argv[] = {arguments[0].data(), arguments[1].data(), arguments[2].data(), arguments[3].data(), nullptr};
	pid_t process = 0;
	if (posix_spawnp(&process, "python3", nullptr, nullptr, argv, environ) != 0)
		return -1;
	int status = 0;
	if (waitpid(process, &status, 0) != process || !WIFEXITED(status))
		return -1;
	return WEXITSTATUS(status);
#endif
}
} // namespace

void helpers::writeEvents(const std::filesystem::path& modFolder, const bool askClaude)
{
	if (askClaude)
		Log(LogLevel::Info) << "<- Asking Claude for events. This takes a few minutes.";
	const auto result = runScript("scripts/ai_events.py", modFolder.string());
	if (result == -1)
		Log(LogLevel::Warning) << "Could not run scripts/ai_events.py, is Python 3 installed? The mod is complete, just without its events.";
	else if (result != 0)
		Log(LogLevel::Warning) << "No events were added, see above. The mod is complete without them.";
}

void helpers::testMod(const std::filesystem::path& modFolder)
{
	Log(LogLevel::Info) << "-> Testing the mod.";
	const auto result = runScript("scripts/test_mod.py", modFolder.string());
	if (result == -1)
		Log(LogLevel::Warning) << "Could not run scripts/test_mod.py, is Python 3 installed? The mod was not tested.";
	else if (result != 0 && result != 1) // 1 is a mod with errors, which the script has reported
		Log(LogLevel::Warning) << "The test did not finish, see above.";
}
