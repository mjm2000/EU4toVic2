#ifndef SCRIPTS_H
#define SCRIPTS_H
#include <filesystem>

// The Python scripts in the converter's scripts folder. They work on a finished mod, and we wait for them.
// Nothing here can fail a conversion: the mod is complete without them.
namespace helpers
{
// Runs ai_events.py. What it writes, it reads from configuration.txt.
void writeEvents(const std::filesystem::path& modFolder, bool askClaude);

// Runs test_mod.py, which reports to the log and to test_report.txt in the mod.
void testMod(const std::filesystem::path& modFolder);
} // namespace helpers

#endif // SCRIPTS_H
