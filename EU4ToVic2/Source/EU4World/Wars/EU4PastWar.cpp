#include "EU4PastWar.h"
#include "CommonRegexes.h"
#include "ParserHelpers.h"

namespace
{
// members in a participant's losses: three numbers each for infantry, cavalry and artillery, then ships.
constexpr size_t LAND_LOSS_ENTRIES = 9;
} // namespace

EU4::PastWar::PastWar(std::istream& theStream)
{
	registerKeys();
	parseStream(theStream);
	clearRegisteredKeywords();
}

void EU4::PastWar::registerKeys()
{
	registerKeyword("name", [this](std::istream& theStream) {
		name = commonItems::getString(theStream);
	});
	registerKeyword("history", [this](std::istream& theStream) {
		parseHistory(theStream);
	});
	registerKeyword("participants", [this](std::istream& theStream) {
		parseParticipant(theStream);
	});
	registerKeyword("original_attacker", [this](std::istream& theStream) {
		originalAttacker = commonItems::getString(theStream);
	});
	registerKeyword("original_defender", [this](std::istream& theStream) {
		originalDefender = commonItems::getString(theStream);
	});
	registerKeyword("outcome", [this](std::istream& theStream) {
		const auto value = commonItems::getInt(theStream);
		if (value == 2)
			outcome = OUTCOME::AttackersWon;
		else if (value == 3)
			outcome = OUTCOME::DefendersWon;
	});
	registerRegex(R"(take_\w+|defend_\w+|\w*superiority|blockade_\w+)", [this](const std::string& unused, std::istream& theStream) {
		parser goalParser;
		goalParser.registerKeyword("casus_belli", [this](std::istream& goalStream) {
			casusBelli = commonItems::getString(goalStream);
		});
		goalParser.registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
		goalParser.parseStream(theStream);
	});
	registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
}

void EU4::PastWar::parseHistory(std::istream& theStream)
{
	parser historyParser;
	historyParser.registerRegex(R"(\d+\.\d+\.\d+)", [this](const std::string& dateString, std::istream& dateStream) {
		const date when(dateString);
		if (!startDate || when < *startDate)
			startDate = when;
		if (!endDate || when > *endDate)
			endDate = when;

		parser entryParser;
		entryParser.registerKeyword("add_attacker", [this](std::istream& entryStream) {
			attackers.insert(commonItems::getString(entryStream));
		});
		entryParser.registerKeyword("add_defender", [this](std::istream& entryStream) {
			defenders.insert(commonItems::getString(entryStream));
		});
		entryParser.registerKeyword("battle", [this, when](std::istream& entryStream) {
			parseBattle(when, entryStream);
		});
		entryParser.registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
		entryParser.parseStream(dateStream);
	});
	historyParser.registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
	historyParser.parseStream(theStream);
}

void EU4::PastWar::parseBattle(const date& when, std::istream& theStream)
{
	Battle battle;
	battle.when = when;

	const auto parseSide = [&battle](std::istream& sideStream, std::string& tag, std::string& commander, int& sideLosses) {
		parser sideParser;
		sideParser.registerKeyword("country", [&tag](std::istream& stream) {
			tag = commonItems::getString(stream);
		});
		sideParser.registerKeyword("commander", [&commander](std::istream& stream) {
			commander = commonItems::getString(stream);
		});
		sideParser.registerKeyword("losses", [&sideLosses](std::istream& stream) {
			sideLosses = commonItems::getInt(stream);
		});
		sideParser.registerRegex("galley|light_ship|heavy_ship|transport", [&battle](const std::string& unused, std::istream& stream) {
			battle.naval = true;
			commonItems::ignoreItem(unused, stream);
		});
		sideParser.registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
		sideParser.parseStream(sideStream);
	};

	parser battleParser;
	battleParser.registerKeyword("name", [&battle](std::istream& stream) {
		battle.name = commonItems::getString(stream);
	});
	battleParser.registerKeyword("location", [&battle](std::istream& stream) {
		battle.location = commonItems::getInt(stream);
	});
	battleParser.registerKeyword("result", [&battle](std::istream& stream) {
		battle.attackerWon = commonItems::getString(stream) == "yes";
	});
	battleParser.registerKeyword("attacker", [&battle, &parseSide](std::istream& stream) {
		parseSide(stream, battle.attacker, battle.attackingCommander, battle.attackerLosses);
	});
	battleParser.registerKeyword("defender", [&battle, &parseSide](std::istream& stream) {
		parseSide(stream, battle.defender, battle.defendingCommander, battle.defenderLosses);
	});
	battleParser.registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
	battleParser.parseStream(theStream);

	++battleCount;
	auto& greatest = battle.naval ? greatestNavalBattle : greatestLandBattle;
	if (!greatest || battle.attackerLosses + battle.defenderLosses > greatest->attackerLosses + greatest->defenderLosses)
		greatest = battle;
}

void EU4::PastWar::parseParticipant(std::istream& theStream)
{
	std::string tag;
	int soldiers = 0;

	parser lossesParser;
	lossesParser.registerKeyword("members", [&soldiers](std::istream& stream) {
		const auto members = commonItems::getInts(stream);
		for (size_t i = 0; i < members.size() && i < LAND_LOSS_ENTRIES; ++i)
			soldiers += members[i];
	});
	lossesParser.registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);

	parser participantParser;
	participantParser.registerKeyword("tag", [&tag](std::istream& stream) {
		tag = commonItems::getString(stream);
	});
	participantParser.registerKeyword("losses", [&lossesParser](std::istream& stream) {
		lossesParser.parseStream(stream);
	});
	participantParser.registerRegex(commonItems::catchallRegex, commonItems::ignoreItem);
	participantParser.parseStream(theStream);

	if (!tag.empty())
		losses[tag] += soldiers;
}
