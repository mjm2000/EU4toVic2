#include "AiEvents.h"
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
int runScript(const std::string& modFolder)
{
#ifdef _WIN32
	const auto quotedFolder = "\"" + modFolder + "\"";
	return static_cast<int>(_spawnlp(_P_WAIT, "python", "python", "-I", "ai_events.py", quotedFolder.c_str(), nullptr));
#else
	std::string arguments[] = {"python3", "-I", "ai_events.py", modFolder};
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

void helpers::writeAiEvents(const std::filesystem::path& modFolder)
{
	Log(LogLevel::Info) << "<- Asking Claude for events. This takes a minute or two.";
	const auto result = runScript(modFolder.string());
	if (result == -1)
		Log(LogLevel::Warning) << "Could not run ai_events.py, is Python 3 installed? The mod is complete, just without AI events.";
	else if (result != 0)
		Log(LogLevel::Warning) << "No AI events were added, see above. The mod is complete without them.";
}
