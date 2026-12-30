#include "CountryHistoryDate.h"
#include "CommonRegexes.h"
#include "ParserHelpers.h"

EU4::CountryHistoryDate::CountryHistoryDate(std::istream& theStream, const std::string& leaderClass)
{
	registerKeys(leaderClass);
	parseStream(theStream);
	clearRegisteredKeywords();
}

void EU4::CountryHistoryDate::registerKeys(const std::string& leaderClass)
{
	registerKeyword("leader", [this](std::istream& theStream) {
		const Leader newLeader(theStream);
		leaders.push_back(newLeader);
	});
	registerRegex("monarch|heir|queen", [this](const std::string& theLeaderClass, std::istream& theStream) {
		const CountryHistoryDate lookForLeader(theStream, theLeaderClass);
		const auto& incLeaders = lookForLeader.getLeaders();
		leaders.insert(leaders.end(), incLeaders.begin(), incLeaders.end());
		if (theLeaderClass == "monarch")
		{
			monarchName = lookForLeader.rulerName;
			monarchDynasty = lookForLeader.dynasty;
		}
		if (!lookForLeader.dynasty.empty())
		{
			dynasty = lookForLeader.dynasty;
			if (!lookForLeader.rulerName.empty())
				rulerName = lookForLeader.rulerName;
		}
	});
	// Heirs who inherit, and consorts who rule for a child. Only the history digest wants them.
	registerRegex("monarch_heir|monarch_foreign_heir|monarch_consort", [this](const std::string& theLeaderClass, std::istream& theStream) {
		const CountryHistoryDate newRuler(theStream, "monarch");
		monarchName = newRuler.rulerName;
		monarchDynasty = newRuler.dynasty;
		if (theLeaderClass == "monarch_consort" && !monarchName.empty())
			monarchName += " (regent)";
	});
	registerKeyword("dynasty", [this, leaderClass](std::istream& theStream) {
		const commonItems::singleString dynastyString(theStream);
		if (leaderClass == "monarch")
			dynasty = dynastyString.getString();
	});
	registerKeyword("name", [this, leaderClass](std::istream& theStream) {
		const commonItems::singleString nameString(theStream);
		if (leaderClass == "monarch")
			rulerName = nameString.getString();
	});
	registerRegex("changed_tag_from|religion|government|primary_culture", [this, leaderClass](const std::string& change, std::istream& theStream) {
		const auto value = commonItems::getString(theStream);
		if (leaderClass.empty()) // rulers have a religion too.
			milestones.emplace_back(change, value);
	});
	registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
}
