#include "MapCleaner.h"
#include <algorithm>
#include <ranges>

namespace
{
constexpr auto maxPasses = 10;
constexpr size_t lightPocketSize = 3;
constexpr size_t strongPocketSize = 6;
constexpr size_t strongCoastalPocketSize = 2;
constexpr size_t lightSmallCountry = 4; // countries up to this size keep their share of a state
constexpr size_t strongSmallCountry = 2;
constexpr auto straitLength = 1; // straits are a single pixel long, see ProvinceAdjacencyMapper
constexpr auto spikeShare = 0.7; // of the land border with a single neighbor
} // namespace

V2::MapCleaner::MapCleaner(std::map<int, Land> theLands,
	 const std::map<int, std::map<int, int>>& theBorders,
	 std::vector<std::set<int>> theStates,
	 std::map<std::string, int> theCapitals):
	 lands(std::move(theLands)), states(std::move(theStates)), capitals(std::move(theCapitals))
{
	for (const auto& [province, land]: lands)
	{
		holdings[land.owner].insert(province);
		const auto& neighbors = theBorders.find(province);
		if (neighbors == theBorders.end())
			continue;
		for (const auto& [neighbor, length]: neighbors->second)
			if (lands.contains(neighbor))
				borders[province].emplace(neighbor, length);
	}
	findLandmasses();
}

void V2::MapCleaner::findLandmasses()
{
	auto number = 0;
	for (const auto& start: lands | std::views::keys)
	{
		if (landmasses.contains(start))
			continue;
		++number;
		landmasses.emplace(start, number);
		std::vector<int> toVisit{start};
		while (!toVisit.empty())
		{
			const auto& neighbors = borders.find(toVisit.back());
			toVisit.pop_back();
			if (neighbors == borders.end())
				continue;
			for (const auto& [neighbor, length]: neighbors->second)
				if (length > straitLength && landmasses.emplace(neighbor, number).second)
					toVisit.push_back(neighbor);
		}
	}
}

std::map<int, std::string> V2::MapCleaner::clean(const STRENGTH strength)
{
	// Every province changes hands once at most, so this ends on its own. The limit is there for safety.
	for (auto pass = 0; pass < maxPasses; ++pass)
	{
		auto changed = dissolvePockets(strength);
		changed |= uniteStates(strength);
		if (strength == STRENGTH::Strong)
			changed |= cutSpikes();
		if (!changed)
			break;
	}
	return changes;
}

bool V2::MapCleaner::dissolvePockets(const STRENGTH strength)
{
	const auto maxSize = strength == STRENGTH::Strong ? strongPocketSize : lightPocketSize;
	auto changed = false;

	std::vector<std::string> owners;
	for (const auto& owner: holdings | std::views::keys)
		owners.push_back(owner);
	for (const auto& owner: owners)
	{
		auto parts = getParts(owner);
		if (parts.size() < 2)
			continue;

		// The part with the capital is the country. Without a capital of its own it's the largest one.
		auto heart = std::ranges::find_if(parts, [this](const auto& part) {
			return std::ranges::any_of(part, [this](const int province) {
				return isCapital(province);
			});
		});
		if (heart == parts.end())
			heart = std::ranges::max_element(parts, {}, [](const auto& part) {
				return part.size();
			});
		parts.erase(heart);

		for (const auto& part: parts)
		{
			if (part.size() > maxSize)
				continue;
			if (std::ranges::any_of(part, [this](const int province) {
					 return changes.contains(province) || isOverseasPort(province);
				 }))
				continue;
			const auto coastal = std::ranges::any_of(part, [this](const int province) {
				return lands.at(province).coastal;
			});
			if (coastal && (strength == STRENGTH::Light || part.size() > strongCoastalPocketSize))
				continue;

			const auto neighbors = getForeignBorders(part);
			if (neighbors.empty())
				continue;
			const auto winner = std::ranges::max_element(neighbors, {}, [](const auto& neighbor) {
				return neighbor.second;
			});
			auto total = 0;
			for (const auto& length: neighbors | std::views::values)
				total += length;
			if (strength == STRENGTH::Light && winner->second * 2 < total)
				continue; // wedged between several countries, nobody has a clear claim

			for (const auto& province: part)
				give(province, winner->first);
			counts.pockets += static_cast<int>(part.size());
			changed = true;
		}
	}
	return changed;
}

bool V2::MapCleaner::uniteStates(const STRENGTH strength)
{
	const auto smallCountry = strength == STRENGTH::Strong ? strongSmallCountry : lightSmallCountry;
	auto changed = false;

	for (const auto& state: states)
	{
		std::map<std::string, std::vector<int>> shares;
		for (const auto& province: state)
			if (const auto& land = lands.find(province); land != lands.end())
				shares[land->second.owner].push_back(province);
		if (shares.size() < 2)
			continue;
		const auto leader = std::ranges::max_element(shares, {}, [](const auto& share) {
			return share.second.size();
		})->first;
		const auto leaderSize = shares.at(leader).size();

		for (const auto& [owner, share]: shares)
		{
			if (owner == leader)
				continue;
			const auto minor = strength == STRENGTH::Strong ? share.size() * 2 <= leaderSize : share.size() == 1 && leaderSize >= 3;
			if (!minor)
				continue;
			for (const auto& province: share)
			{
				if (holdings.at(owner).size() <= smallCountry || !mayLeave(province))
					continue;
				if (!getForeignBorders({province}).contains(leader))
					continue;
				give(province, leader);
				++counts.states;
				changed = true;
			}
		}
	}
	return changed;
}

bool V2::MapCleaner::cutSpikes()
{
	auto changed = false;
	for (const auto& [province, neighbors]: borders)
	{
		const auto owner = lands.at(province).owner;
		if (holdings.at(owner).size() <= strongSmallCountry || !mayLeave(province))
			continue;
		auto total = 0;
		for (const auto& length: neighbors | std::views::values)
			total += length;
		for (const auto& [neighbor, length]: getForeignBorders({province}))
		{
			if (length < total * spikeShare)
				continue;
			give(province, neighbor);
			++counts.spikes;
			changed = true;
			break;
		}
	}
	return changed;
}

std::vector<std::set<int>> V2::MapCleaner::getParts(const std::string& owner) const
{
	std::vector<std::set<int>> parts;
	auto remaining = holdings.at(owner);
	while (!remaining.empty())
	{
		std::set<int> part;
		std::vector<int> toVisit{*remaining.begin()};
		remaining.erase(remaining.begin());
		while (!toVisit.empty())
		{
			const auto province = toVisit.back();
			toVisit.pop_back();
			part.insert(province);
			const auto& neighbors = borders.find(province);
			if (neighbors == borders.end())
				continue;
			for (const auto& neighbor: neighbors->second | std::views::keys)
				if (remaining.erase(neighbor) > 0)
					toVisit.push_back(neighbor);
		}
		parts.push_back(std::move(part));
	}
	return parts;
}

std::map<std::string, int> V2::MapCleaner::getForeignBorders(const std::set<int>& provinces) const
{
	std::map<std::string, int> lengths;
	for (const auto& province: provinces)
	{
		const auto& neighbors = borders.find(province);
		if (neighbors == borders.end())
			continue;
		for (const auto& [neighbor, length]: neighbors->second)
			if (lands.at(neighbor).owner != lands.at(province).owner)
				lengths[lands.at(neighbor).owner] += length;
	}
	return lengths;
}

bool V2::MapCleaner::isCapital(const int province) const
{
	const auto& capital = capitals.find(lands.at(province).owner);
	return capital != capitals.end() && capital->second == province;
}

bool V2::MapCleaner::isOverseasPort(const int province) const
{
	const auto& land = lands.at(province);
	if (!land.coastal)
		return false;
	const auto& capital = capitals.find(land.owner);
	if (capital == capitals.end() || !lands.contains(capital->second))
		return false;
	return lands.at(capital->second).continent != land.continent || landmasses.at(capital->second) != landmasses.at(province);
}

bool V2::MapCleaner::wouldSplitOwner(const int province) const
{
	// Only the province's own neighbors can lose touch with each other.
	const auto& owner = lands.at(province).owner;
	std::set<int> friends;
	if (const auto& neighbors = borders.find(province); neighbors != borders.end())
		for (const auto& neighbor: neighbors->second | std::views::keys)
			if (lands.at(neighbor).owner == owner)
				friends.insert(neighbor);
	if (friends.size() < 2)
		return false;

	std::set<int> visited{province, *friends.begin()};
	std::vector<int> toVisit{*friends.begin()};
	friends.erase(friends.begin());
	while (!toVisit.empty() && !friends.empty())
	{
		const auto current = toVisit.back();
		toVisit.pop_back();
		for (const auto& neighbor: borders.at(current) | std::views::keys)
		{
			if (lands.at(neighbor).owner != owner || !visited.insert(neighbor).second)
				continue;
			friends.erase(neighbor);
			toVisit.push_back(neighbor);
		}
	}
	return !friends.empty();
}

bool V2::MapCleaner::mayLeave(const int province) const
{
	return !changes.contains(province) && !isCapital(province) && !isOverseasPort(province) && !wouldSplitOwner(province);
}

void V2::MapCleaner::give(const int province, const std::string& newOwner)
{
	auto& owner = lands.at(province).owner;
	holdings.at(owner).erase(province);
	owner = newOwner;
	holdings.at(newOwner).insert(province);
	changes[province] = newOwner;
}
