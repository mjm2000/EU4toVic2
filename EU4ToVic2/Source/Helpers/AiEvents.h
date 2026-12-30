#ifndef AI_EVENTS_H
#define AI_EVENTS_H
#include <filesystem>

namespace helpers
{
// Runs ai_events.py on a finished mod and waits for it. Failing is fine, the mod is complete without the events.
void writeAiEvents(const std::filesystem::path& modFolder);
} // namespace helpers

#endif // AI_EVENTS_H
