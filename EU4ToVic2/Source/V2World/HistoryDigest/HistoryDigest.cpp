#include "HistoryDigest.h"
#include "Configuration.h"
#include "CountryMappings/CountryMappings.h"
#include "EU4World/World.h"
#include "Log.h"
#include "OSCompatibilityLayer.h"
#include "ProvinceMappings/ProvinceMapper.h"
#include <cstdio>
#include <fstream>
#include <map>
#include <ranges>
#include <set>
#include <tuple>

namespace
{
bool isValidUTF8(const std::string& text)
{
	for (size_t i = 0; i < text.size();)
	{
		const auto lead = static_cast<unsigned char>(text[i]);
		size_t length = 0;
		if (lead < 0x80)
			length = 1;
		else if (lead >= 0xC2 && lead <= 0xDF)
			length = 2;
		else if (lead >= 0xE0 && lead <= 0xEF)
			length = 3;
		else if (lead >= 0xF0 && lead <= 0xF4)
			length = 4;
		else
			return false;
		if (i + length > text.size())
			return false;
		for (size_t j = 1; j < length; ++j)
			if ((static_cast<unsigned char>(text[i + j]) & 0xC0) != 0x80)
				return false;
		i += length;
	}
	return true;
}

template <typename Range, typename Writer> void outputList(std::ostream& output, const Range& items, Writer writer)
{
	output << "[";
	auto first = true;
	for (const auto& item: items)
	{
		if (!first)
			output << ", ";
		first = false;
		writer(item);
	}
	output << "]";
}

std::string quoteDate(const date& when)
{
	return "\"" + when.toString() + "\"";
}
} // namespace

std::string V2::HistoryDigest::quote(const std::string& text)
{
	const auto utf8 = isValidUTF8(text) ? text : commonItems::convertWin1252ToUTF8(text);
	std::string quoted = "\"";
	for (const auto character: utf8)
	{
		if (character == '"' || character == '\\')
		{
			quoted += '\\';
			quoted += character;
		}
		else if (static_cast<unsigned char>(character) < 0x20)
		{
			char escaped[8];
			std::snprintf(escaped, sizeof escaped, "\\u%04x", static_cast<unsigned int>(character));
			quoted += escaped;
		}
		else
		{
			quoted += character;
		}
	}
	return quoted + "\"";
}

void V2::HistoryDigest::output(const std::filesystem::path& fileName) const
{
	std::ofstream output(fileName);
	if (!output.is_open())
	{
		// Nothing in the mod itself needs this file.
		Log(LogLevel::Warning) << "Could not write " << fileName.string();
		return;
	}

	output << "{\n";
	output << "\"format\": 1,\n";
	output << "\"start_date\": " << quoteDate(theConfiguration.getStartEU4Date()) << ",\n";
	output << "\"end_date\": " << quoteDate(theConfiguration.getLastEU4Date()) << ",\n";
	output << "\"gfm\": " << (theConfiguration.isGfmEnabled() ? "true" : "false") << ",\n";
	output << "\"player\": " << quote(sourceWorld.getPlayerTag()) << ",\n";
	outputCountries(output);
	output << ",\n";
	outputWars(output);
	output << ",\n";
	outputTransfers(output);
	output << ",\n";
	outputNames(output);
	output << "\n}\n";
}

void V2::HistoryDigest::outputCountries(std::ostream& output) const
{
	output << "\"countries\": {";
	auto first = true;
	for (const auto& [tag, country]: sourceWorld.getCountries())
	{
		const auto& v2Tag = countryMapper.getV2Tag(tag);
		if (!v2Tag)
			continue;
		output << (first ? "\n" : ",\n");
		first = false;
		output << quote(tag) << ": {\"vic2\": " << quote(*v2Tag);
		if (country->getHolyRomanEmperor())
			output << ", \"hre_emperor\": true";
		if (country->getInHRE())
			output << ", \"in_hre\": true";
		if (country->isRevolutionary())
			output << ", \"revolutionary\": true";
		if (country->isColony())
			output << ", \"colony\": true";
		output << ", \"rulers\": ";
		outputList(output, country->getRulers(), [&output](const auto& ruler) {
			output << "[" << quoteDate(ruler.since) << ", " << quote(ruler.name) << ", " << quote(ruler.dynasty) << "]";
		});
		output << ", \"milestones\": ";
		outputList(output, country->getMilestones(), [&output](const auto& milestone) {
			output << "[" << quoteDate(milestone.when) << ", " << quote(milestone.change) << ", " << quote(milestone.value) << "]";
		});
		output << "}";
	}
	output << "\n}";
}

void V2::HistoryDigest::outputWars(std::ostream& output) const
{
	const auto outputTags = [&output](const std::set<std::string>& tags) {
		outputList(output, tags, [&output](const auto& tag) {
			output << quote(tag);
		});
	};
	const auto outputBattle = [&output](const std::string& key, const std::optional<EU4::PastWar::Battle>& battle) {
		if (!battle)
			return;
		output << ", " << quote(key) << ": {\"name\": " << quote(battle->name) << ", \"date\": " << quoteDate(battle->when)
				 << ", \"attacker_won\": " << (battle->attackerWon ? "true" : "false") << ", \"attacker\": " << quote(battle->attacker)
				 << ", \"defender\": " << quote(battle->defender) << ", \"attacking_commander\": " << quote(battle->attackingCommander)
				 << ", \"defending_commander\": " << quote(battle->defendingCommander) << ", \"attacker_losses\": " << battle->attackerLosses
				 << ", \"defender_losses\": " << battle->defenderLosses << "}";
	};

	output << "\"wars\": [";
	auto first = true;
	for (const auto& war: sourceWorld.getPastWars())
	{
		if (!war.getStartDate() || !war.getEndDate())
			continue;
		output << (first ? "\n" : ",\n");
		first = false;
		output << "{\"name\": " << quote(war.getName());
		output << ", \"start\": " << quoteDate(*war.getStartDate()) << ", \"end\": " << quoteDate(*war.getEndDate());
		output << ", \"attackers\": ";
		outputTags(war.getAttackers());
		output << ", \"defenders\": ";
		outputTags(war.getDefenders());
		output << ", \"original_attacker\": " << quote(war.getOriginalAttacker()) << ", \"original_defender\": " << quote(war.getOriginalDefender());
		output << ", \"casus_belli\": " << quote(war.getCasusBelli());
		output << ", \"outcome\": ";
		switch (war.getOutcome())
		{
			case EU4::PastWar::OUTCOME::AttackersWon:
				output << "\"attackers\"";
				break;
			case EU4::PastWar::OUTCOME::DefendersWon:
				output << "\"defenders\"";
				break;
			case EU4::PastWar::OUTCOME::Inconclusive:
				output << "\"inconclusive\"";
				break;
		}
		output << ", \"battles\": " << war.getBattleCount();
		outputBattle("land_battle", war.getGreatestLandBattle());
		outputBattle("naval_battle", war.getGreatestNavalBattle());
		output << ", \"losses\": {";
		auto firstLoss = true;
		for (const auto& [tag, soldiers]: war.getLosses())
		{
			if (soldiers == 0)
				continue;
			output << (firstLoss ? "" : ", ") << quote(tag) << ": " << soldiers;
			firstLoss = false;
		}
		output << "}}";
	}
	output << "\n]";
}

void V2::HistoryDigest::outputTransfers(std::ostream& output) const
{
	std::map<std::tuple<date, std::string, std::string>, std::set<int>> transfers; // when, from, to, Vic2 provinces
	for (const auto& [provinceID, province]: sourceWorld.getProvinces())
	{
		const auto& owners = province->getOwnershipHistory();
		for (size_t i = 1; i < owners.size(); ++i)
		{
			// Entries at or before the start date only set up the map.
			if (owners[i].first <= theConfiguration.getStartEU4Date() || owners[i].second == owners[i - 1].second)
				continue;
			const auto& vic2Provinces = provinceMapper.getVic2ProvinceNumbers(provinceID);
			if (vic2Provinces.empty())
				continue;
			transfers[{owners[i].first, owners[i - 1].second, owners[i].second}].insert(vic2Provinces.begin(), vic2Provinces.end());
		}
	}

	output << "\"transfers\": [";
	auto first = true;
	for (const auto& [transfer, provinces]: transfers)
	{
		const auto& [when, from, to] = transfer;
		output << (first ? "\n" : ",\n");
		first = false;
		output << "[" << quoteDate(when) << ", " << quote(from) << ", " << quote(to) << ", ";
		outputList(output, provinces, [&output](const auto province) {
			output << province;
		});
		output << "]";
	}
	output << "\n]";
}

void V2::HistoryDigest::outputNames(std::ostream& output) const
{
	// Many of the countries in old wars are long gone, so gather names for every tag we mentioned.
	std::set<std::string> tags;
	for (const auto& tag: sourceWorld.getCountries() | std::views::keys)
		tags.insert(tag);
	for (const auto& war: sourceWorld.getPastWars())
	{
		tags.insert(war.getAttackers().begin(), war.getAttackers().end());
		tags.insert(war.getDefenders().begin(), war.getDefenders().end());
	}
	for (const auto& province: sourceWorld.getProvinces() | std::views::values)
		for (const auto& owner: province->getOwnershipHistory() | std::views::values)
			tags.insert(owner);

	output << "\"names\": {";
	auto first = true;
	for (const auto& tag: tags)
	{
		std::string name;
		if (const auto& country = sourceWorld.getCountry(tag); country)
			name = country->getName("english");
		if (name.empty())
			name = sourceWorld.getEU4Localization().getText(tag, "english").value_or("");
		if (name.empty())
			continue;
		output << (first ? "\n" : ",\n") << quote(tag) << ": " << quote(name);
		first = false;
	}
	output << "\n}";
}
