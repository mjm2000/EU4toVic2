#include "V2World.h"
#include "../EU4World/World.h"
#include "../Helpers/TechValues.h"
#include "../Mappers/Pops/CustomPopShaping.h"
#include "../Mappers/Pops/PopMapper.h"
#include "../Mappers/ProvinceAdjacency/ProvinceAdjacencyMapper.h"
#include "../Mappers/TechGroups/TechGroupsMapper.h"
#include "CommonFunctions.h"
#include "Configuration.h"
#include "CultureGroups/CultureGroup.h"
#include "Flags/Flags.h"
#include "HistoryDigest/HistoryDigest.h"
#include "Log.h"
#include "MapCleaner/MapCleaner.h"
#include "OSCompatibilityLayer.h"
#include <algorithm>
#include <cfloat>
#include <filesystem>
#include <fstream>
#include <queue>
#include <ranges>
#include <regex>

constexpr int MAX_EQUALITY_COUNTRIES = 5;
constexpr int MAX_LIBERTY_COUNTRIES = 20;

V2::World::World(const EU4::World& sourceWorld,
	 const mappers::IdeaEffectMapper& ideaEffectMapper,
	 const mappers::TechGroupsMapper& techGroupsMapper,
	 const commonItems::ConverterVersion& converterVersion):
	 historicalData(sourceWorld.getHistoricalData())
{
	Log(LogLevel::Progress) << "45 %";

	Log(LogLevel::Info) << "Parsing cultural union mappings.";
	culturalUnionMapper = std::make_unique<mappers::CulturalUnionMapper>(theConfiguration.getConfigurable("unions.txt"));
	Log(LogLevel::Info) << "Parsing nationalities mappings.";
	culturalNationalitiesMapper = std::make_unique<mappers::CulturalUnionMapper>(theConfiguration.getConfigurable("nationals.txt"));
	religionMapper.scrapeCustomReligions();

	Log(LogLevel::Info) << "*** Hello Vicky 2, creating world. ***";
	Log(LogLevel::Info) << "-> Importing Provinces";
	importProvinces();
	Log(LogLevel::Progress) << "46 %";

	Log(LogLevel::Info) << "-> Importing Vanilla Pops";
	importDefaultPops();
	Log(LogLevel::Progress) << "47 %";

	Log(LogLevel::Info) << "-> Importing Potential Countries";
	importPotentialCountries();
	Log(LogLevel::Progress) << "48 %";

	Log(LogLevel::Info) << "-> Loading Country Mapping Rules";
	countryMapper.createMappings(sourceWorld.getCultureGroupsMapper(), sourceWorld.getCountries(), provinceMapper);
	Log(LogLevel::Progress) << "49 %";

	Log(LogLevel::Info) << "-> Loading Culture Mapping Rules";
	initializeCultureMappers();
	mappingChecker.check(sourceWorld, provinceMapper, religionMapper, cultureMapper);
	Log(LogLevel::Progress) << "50 %";

	Log(LogLevel::Info) << "-> Pouring From Hollow Into Empty";
	cultureGroupsMapper.importNeoCultures(sourceWorld.getRegions(), sourceWorld.getCultureGroupsMapper(), cultureMapper);
	cultureGroupsMapper.importDynamicCultures(sourceWorld.getCultureGroupsMapper());
	Log(LogLevel::Progress) << "51 %";

	Log(LogLevel::Info) << "-> Converting Countries";
	convertCountries(sourceWorld, ideaEffectMapper);
	Log(LogLevel::Progress) << "52 %";

	Log(LogLevel::Info) << "-> Converting Provinces";
	convertProvinces(sourceWorld, techGroupsMapper, sourceWorld.getRegions());
	if (theConfiguration.getMapCleanup() != Configuration::MAPCLEANUP::None)
	{
		Log(LogLevel::Info) << "-> Straightening Borders";
		cleanUpMap();
	}
	Log(LogLevel::Progress) << "53 %";

	Log(LogLevel::Info) << "-> Cataloguing Invasive Fauna";
	transcribeNeoCultures();
	Log(LogLevel::Progress) << "54 %";

	Log(LogLevel::Info) << "-> Converting Diplomacy";
	diplomacy.convertDiplomacy(sourceWorld.getDiplomaticAgreements(), countryMapper, countries);
	diplomacy.sphereHRE(sourceWorld.decentralizedHRE(), getHreEmperor(), countries);
	Log(LogLevel::Progress) << "55 %";

	Log(LogLevel::Info) << "-> Setting Up States";
	setupStates();
	Log(LogLevel::Progress) << "57 %";

	Log(LogLevel::Info) << "-> Generating Unciv Reforms";
	convertUncivReforms(sourceWorld, techGroupsMapper);
	Log(LogLevel::Progress) << "58 %";

	Log(LogLevel::Info) << "-> Converting Technology Levels";
	convertTechs();
	Log(LogLevel::Progress) << "59 %";

	Log(LogLevel::Info) << "-> Distributing Factories";
	allocateFactories(sourceWorld);
	Log(LogLevel::Progress) << "60 %";

	Log(LogLevel::Info) << "-> Distributing Pops";
	setupPops(sourceWorld);
	Log(LogLevel::Progress) << "61 %";

	if (theConfiguration.isVN())
	{
		Log(LogLevel::Info) << "-> Assigning Colonies to VN Countries";
		distributeVNColonies();
	}

	Log(LogLevel::Info) << "-> Releasing Invasive Fauna Into Colonies";
	modifyPrimaryAndAcceptedCultures();
	Log(LogLevel::Progress) << "62 %";

	Log(LogLevel::Info) << "-> Monitoring Native Fauna Reaction";
	addAcceptedCultures(sourceWorld.getRegions());
	Log(LogLevel::Progress) << "63 %";

	Log(LogLevel::Info) << "-> Dropping Infected AI Cores";
	dropCores();
	Log(LogLevel::Progress) << "64 %";

	Log(LogLevel::Info) << "-> Dropping Poorly-Shaped States";
	dropStates(techGroupsMapper);
	Log(LogLevel::Progress) << "65 %";

	Log(LogLevel::Info) << "-> Merging Nations";
	processShatteredHre(sourceWorld.getShatteredHreTag());
	decentralizeHRE(sourceWorld.decentralizedHRE(), getHreEmperor());
	addUnions(sourceWorld.decentralizedHRE(), getHreEmperor());

	Log(LogLevel::Info) << "-> Invoking the Undead";
	updateDeadNations();

	Log(LogLevel::Progress) << "66 %";

	Log(LogLevel::Info) << "-> Converting Armies and Navies";
	convertArmies();
	Log(LogLevel::Progress) << "67 %";

	Log(LogLevel::Info) << "-> Converting Ongoing Conflicts";
	convertWars(sourceWorld);
	Log(LogLevel::Progress) << "68 %";

	Log(LogLevel::Info) << "-> Describing Religion";
	addReligionCulture();
	Log(LogLevel::Progress) << "69 %";

	Log(LogLevel::Info) << "-> Converting Botanical Definitions";
	transcribeHistoricalData();
	Log(LogLevel::Progress) << "70 %";

	Log(LogLevel::Info) << "-> Converting country flags";
	convertCountryFlags();
	Log(LogLevel::Progress) << "71 %";

	if (theConfiguration.isHybridEnabled())
	{
		Log(LogLevel::Info) << "-> Update country details";
		updateCountryDetails();
		Log(LogLevel::Progress) << "72 %";
	}

	Log(LogLevel::Info) << "-> Localizing Provinces";
	localizeProvinces();
	Log(LogLevel::Progress) << "73 %";

	Log(LogLevel::Info) << "-> Setting up the world";
	addSetupDecisions();

	Log(LogLevel::Info) << "---> Le Dump <---";
	output(converterVersion, sourceWorld.getEU4Localization());

	Log(LogLevel::Info) << "<- Writing History Digest";
	HistoryDigest(sourceWorld, countryMapper, provinceMapper).output("output" / theConfiguration.getOutputName() / "history_digest.json");

	Log(LogLevel::Info) << "*** Goodbye, Vicky 2, and godspeed. ***";
}

void V2::World::cleanUpMap()
{
	auto mapFolder = theConfiguration.getVic2Path() / "map";
	if (!commonItems::DoesFileExist(mapFolder / "provinces.bmp"))
		mapFolder = theConfiguration.getVanillaVic2Path() / "map";
	const mappers::ProvinceAdjacencyMapper adjacencyMapper(mapFolder);
	if (adjacencyMapper.getBorders().empty())
	{
		Log(LogLevel::Warning) << "Could not read the map in " << mapFolder.string() << ", borders stay as they are.";
		return;
	}

	std::map<int, MapCleaner::Land> lands;
	std::set<std::set<int>> states;
	for (const auto& [provinceID, province]: provinces)
	{
		if (province->getEU4IDs().empty() || !countries.contains(province->getOwner()))
			continue;
		lands.emplace(provinceID, MapCleaner::Land{province->getOwner(), province->getContinent(), province->isCoastal()});
		states.insert(stateMapper.getAllProvincesInState(provinceID));
	}
	std::map<std::string, int> capitals;
	for (const auto& [tag, country]: countries)
		if (const auto& capital = lands.find(country->getCapital()); capital != lands.end() && capital->second.owner == tag)
			capitals.emplace(tag, country->getCapital());

	MapCleaner cleaner(lands, adjacencyMapper.getBorders(), {states.begin(), states.end()}, capitals);
	const auto changes = cleaner.clean(
		 theConfiguration.getMapCleanup() == Configuration::MAPCLEANUP::Strong ? MapCleaner::STRENGTH::Strong : MapCleaner::STRENGTH::Light);

	for (const auto& [provinceID, newOwner]: changes)
	{
		const auto& province = provinces.at(provinceID);
		const auto oldOwner = province->getOwner();
		Log(LogLevel::Debug) << "Province " << provinceID << " (" << province->getName() << ") goes from " << oldOwner << " to " << newOwner;
		countries.at(oldOwner)->removeProvinceID(provinceID);
		countries.at(newOwner)->addProvince(province);
		province->setOwner(newOwner);
		province->setController(newOwner);

		// The border has always been there: the old owner forgets the place, the new one considers it its own.
		auto cores = province->getCores();
		cores.erase(oldOwner);
		cores.insert(newOwner);
		province->replaceCores(cores);
	}
	// It becomes part of the new owner's state next door, colonial or not.
	for (const auto& [provinceID, newOwner]: changes)
	{
		for (const auto& neighborID: stateMapper.getAllProvincesInState(provinceID))
		{
			const auto& neighbor = provinces.find(neighborID);
			if (neighbor == provinces.end() || changes.contains(neighborID) || neighbor->second->getOwner() != newOwner)
				continue;
			provinces.at(provinceID)->setColonial(neighbor->second->getColonyLevel());
			provinces.at(provinceID)->setTerritorialCore(neighbor->second->isTerritorialCore());
			break;
		}
	}

	const auto& counts = cleaner.getCounts();
	Log(LogLevel::Info) << "<> " << changes.size() << " provinces changed hands: " << counts.pockets << " in pockets, " << counts.states
							  << " in shared states, " << counts.spikes << " in spikes.";
}

void V2::World::distributeVNColonies()
{
	// We're distributing all out of scope provinces that relate to countries within scope to whatever tag owns key provinces for each colony
	// Key provinces are all within scope, ie. London for British India

	for (const auto& colony: vnColonialMapper.getVNColonies())
	{
		if (!colony.getKeyProvince())
		{
			Log(LogLevel::Warning) << "VN Colony " << colony.getName() << " has no key province defined!";
			continue; // Mapping error.
		}
		const auto& keyProvince = provinces.find(colony.getKeyProvince());
		if (keyProvince == provinces.end())
		{
			Log(LogLevel::Warning) << "VN Colony " << colony.getName() << " has invalid key province defined!";
			continue; // Mapping error.
		}
		const auto& keyProvinceOwner = keyProvince->second->getOwner();
		if (keyProvinceOwner.empty())
		{
			Log(LogLevel::Warning) << "VN Colony " << colony.getName() << " has no key province owner!";
			continue; // Save error.
		}
		const auto& overlordCountry = countries.find(keyProvinceOwner);
		if (overlordCountry == countries.end())
		{
			Log(LogLevel::Warning) << "VN Colony " << colony.getName() << " has uninitialized key province owner!";
			continue; // God knows what went wrong there.
		}

		bool assignmentRun = false;
		bool clearRun = false;
		// Let's reassign the provinces.
		for (const auto& provinceID: colony.getProvinces())
		{
			const auto& province = provinces.find(provinceID);
			if (province == provinces.end())
			{
				Log(LogLevel::Warning) << "VN Colony " << colony.getName() << " province " << provinceID << " doesn't exist!";
				continue;
			}

			// Do we even need to do anything?
			if (province->second->getOwner() == keyProvinceOwner)
				continue; // We're good.

			// Try to remove it from old owner if any.
			if (!province->second->getOwner().empty())
			{
				const auto& oldOwner = countries.find(province->second->getOwner());
				if (oldOwner != countries.end())
					oldOwner->second->removeProvinceID(province->first);
			}

			// For russia and similar we decolonize unless key province owned by specific tag.
			if (!colony.getDecolonizeBlocker().empty() && keyProvinceOwner != colony.getDecolonizeBlocker())
			{
				province->second->setOwner(std::string());
				province->second->setController(std::string());
				clearRun = true;
			}
			else
			{
				province->second->setOwner(keyProvinceOwner);
				province->second->setController(keyProvinceOwner);
				overlordCountry->second->addProvince(province->second);
				assignmentRun = true;
			}
		}
		if (assignmentRun)
			Log(LogLevel::Info) << "-- VN colony " << colony.getName() << " reassigned to " << keyProvinceOwner;
		if (clearRun)
			Log(LogLevel::Info) << "-- VN colony " << colony.getName() << " cleared.";
	}
}

void V2::World::localizeProvinces()
{
	for (const auto& [provinceID, province]: provinces)
	{
		const auto& ownerTag = province->getOwner();
		if (ownerTag.empty())
			continue;
		if (!countries.contains(ownerTag))
			continue;
		const auto& owner = countries.at(ownerTag);
		const auto& culture = owner->getPrimaryCulture();
		const auto& rename = provinceRenamingsMapper.getRename(provinceID, culture);
		if (!rename)
			continue;
		localizedProvinces.emplace(provinceID, *rename);
	}
	Log(LogLevel::Info) << "<> " << localizedProvinces.size() << " provinces marked for renaming.";
}

void V2::World::updateDeadNations()
{
	// We're updating dead nations with definitions from our predefined data file.
	for (const auto& [tag, country]: countries)
		if (country->getProvinces().empty()) // Dead as a doornail.
		{
			const auto& definition = deadDefinitionMapper.getDeadDefinitionForTag(tag);
			if (!definition)
				continue;
			if (definition->culture)
				country->setPrimaryCulture(*definition->culture);
			if (definition->religion)
				country->setReligion(*definition->religion);
			if (definition->government)
				country->setGovernment(*definition->government);
			if (definition->capital)
				country->setCapital(*definition->capital);
			if (definition->civilized)
				country->setCivilized(*definition->civilized);
			for (const auto& acceptedCulture: definition->acceptedCultures)
				country->addAcceptedCulture(acceptedCulture);
		}
}


void V2::World::addReligionCulture()
{
	for (const auto& country: countries)
	{
		std::string cultureReligion = "zzz_religion_";
		if (country.second->getReligion().empty())
			cultureReligion += "noreligion";
		else
			cultureReligion += country.second->getReligion();
		country.second->addAcceptedCulture(cultureReligion);
		country.second->addCountryFlag("religi");
	}
}

void V2::World::convertCountryFlags()
{
	const auto& theFlags = countryFlags.getFlags();

	// A later start marks the same missions as completed for everybody. Those say nothing about a country.
	std::map<std::string, size_t> missionCounts;
	size_t sourceCountries = 0;
	for (const auto& country: countries)
		if (const auto& srcCountry = country.second->getSourceCountry(); srcCountry)
		{
			++sourceCountries;
			for (const auto& mission: srcCountry->getCompletedMissions())
				++missionCounts[mission];
		}

	for (const auto& country: countries)
	{
		if (const auto& srcCountry = country.second->getSourceCountry(); srcCountry)
		{
			// missions and government reforms can be mapped as mission_NAME and reform_NAME
			auto sourceFlags = srcCountry->getFlags();
			for (const auto& mission: srcCountry->getCompletedMissions())
				if (missionCounts[mission] * 2 <= sourceCountries || missionCounts[mission] == 1)
					sourceFlags.insert("mission_" + mission);
			for (const auto& reform: srcCountry->getReforms())
				sourceFlags.insert("reform_" + reform);
			for (const auto& flag: sourceFlags)
			{
				if (auto flagRangeItr = theFlags.equal_range(flag); flagRangeItr.first != theFlags.end())
				{
					while (flagRangeItr.first != flagRangeItr.second)
					{
						country.second->addCountryFlag(flagRangeItr.first->second);
						++flagRangeItr.first;
					}
				}
			}
		}
	}
}


void V2::World::dropStates(const mappers::TechGroupsMapper& techGroupsMapper)
{
	// States generally exist in undefined/untrusted (EU4) state unless they are colonies in progress, which are level 1.
	//
	// This function DROPS states to territory status if they do not contain civilized people.
	// If the owner is uncivilized, it RISES any states to states and will fastforward any colonies in progress to full states too.

	for (const auto& country: countries)
	{
		// Are we uncivilized?
		if (!country.second->isCivilized())
		{
			// State everything.
			for (const auto& state: country.second->getStates())
				state->setProvincesAsStates();
		}
		else
		{
			// We go state by state.
			for (const auto& state: country.second->getStates())
			{
				// First we look for cores and state the state if it contains containing our core(s).
				auto hasCore = false;
				for (const auto& province: state->getProvinces())
				{
					if (province->hasCore(country.first))
						hasCore = true;
				}
				if (hasCore)
				{
					state->setProvincesAsStates();
					continue;
				}

				// Otherwise, we need to look at the population. Do we have a westernization score for the dominant culture?
				auto hasCivilizedPeople = false;
				for (const auto& province: state->getProvinces())
				{
					const auto& majorityCulture = province->getDominantCulture();
					if (majorityCulture)
					{
						const auto score = techGroupsMapper.getWesternizationFromCulture(*majorityCulture);
						if (score == 10)
							hasCivilizedPeople = true;
					}
				}
				if (hasCivilizedPeople)
				{
					// A single province in a state containing civilized people is sufficient.
					state->setProvincesAsStates();
				}
				else
				{
					// We didn't find cores nor civilized people (or lack westernization scores), so we're dropping state to territory.
					state->setProvincesAsTerritories();
				}
			}
		}
	}
}

void V2::World::dropCores()
{
	// This function is used to drop EXTANT country cores over all (owned or not) provinces where they do not have primary/accepted culture dominance.
	// Exception 1: Province is on same continent as capital.
	// Exception 2: VN provinces out of scope are untouched.

	// Dead (EXTINCT) country cores will remain so something can be released, unless overridden via configuration.

	// This is quicker if we first build a country/culture cache and then check against it then iterate through
	// every province and do multiple unneeded checks.

	std::map<std::string, std::set<std::string>> theCache; // tag, accepted cultures cache
	std::set<std::string> deadCache;								 // dead countries where we need to preserve cores as they have no cultures.

	for (const auto& country: countries)
	{
		theCache[country.first] = country.second->getAcceptedCultures();
		if (!country.second->getPrimaryCulture().empty())
			theCache[country.first].insert(country.second->getPrimaryCulture());

		// Take heed - dead countries are both those that are bonafide dead as well as those that died during conversion.
		if (country.second->getProvinces().empty())
			deadCache.insert(country.first);
	}

	for (const auto& province: provinces | std::views::values)
	{
		if (province->getCores().empty()) // Don't waste time
			continue;

		if (theConfiguration.isVN() && province->getEU4IDs().empty()) // do not touch out-of-scope provinces for VN!
			continue;

		const auto dominantCulture = province->getDominantCulture();
		if (!dominantCulture) // Let's not drop anything if we don't know what should remain.
			continue;
		std::set<std::string> survivingCores;

		for (const auto& core: province->getCores())
		{
			// Dead countries take priority.
			if (deadCache.contains(core))
			{
				if (theConfiguration.getRemoveType() == Configuration::DEADCORES::AllCores)
					continue; // no dead ones, thank you.
				if (theConfiguration.getRemoveType() == Configuration::DEADCORES::LeaveAll)
				{
					survivingCores.insert(core); // inserting automatically.
					continue;
				}
				// Otherwise, check for culture below as normal.
			}

			// Is this owner core on a province of it's continent?
			if (core == province->getOwner())
			{
				if (countries.contains(core) && countries.at(core)->getCapital() != 0)
				{
					auto capital = countries.at(core)->getCapital();
					auto capitalContinent = provinces.at(capital)->getContinent();
					if (province->getContinent() == capitalContinent)
					{
						survivingCores.insert(core); // We don't delete our owned cores on same continent.
						continue;
					}
				}
			}

			const auto& cacheItr = theCache.find(core);
			if (cacheItr == theCache.end())
				continue; // Dropping unrecognized core;
			// This province has core's (tag's) accepted culture, we can retain this core.
			if (cacheItr->second.contains(*dominantCulture))
				survivingCores.insert(cacheItr->first);
		}
		if (province->getHRECore())
			survivingCores.insert(*province->getHRECore());
		province->replaceCores(survivingCores);
	}
}

void V2::World::addAcceptedCultures(const EU4::Regions& eu4Regions)
{
	// Accepted cultures at this stage only contain neocultures (if > 0.15) and ex-primary culture if neoculture took over.
	// We will do a census among our full cores and add only those accepted cultures that are relevant to us, eu4 and cultural
	// unions be damned. Vic2 cultural unions are exceptions and WILL add accepted cultures.

	for (const auto& country: countries)
	{
		if (country.second->getProvinces().empty())
			continue;								// don't disturb the dead
		std::map<std::string, long> census; // culture, population.

		// First, the census.
		for (const auto& province: country.second->getProvinces())
		{
			if (!province.second->hasCore(country.first))
				continue; // We don't census EU4/Vic2 territories.

			const auto& pops = province.second->getPopsForOutput();
			if (!pops)
				continue;
			for (const auto& pop: pops->second)
			{
				const auto culture = pop->getCulture();
				const auto size = pop->getSize();
				census[culture] += size;
			}
		}

		long totalPopulation = 0;
		for (const auto& entry: census)
			totalPopulation += entry.second;
		if (!totalPopulation)
			continue;

		const auto& primaryCulture = country.second->getPrimaryCulture();
		auto acceptedCultures = country.second->getAcceptedCultures();
		const auto& cultureGroup = cultureGroupsMapper.getGroupForCulture(primaryCulture);
		if (!cultureGroup)
			return;
		auto cultureGroupCultures = cultureGroup->getCultures();
		const auto sameGroupThreshold = acceptedCultureThresholdsMapper.getSameGroup();
		const auto foreignThreshold = acceptedCultureThresholdsMapper.getForeignGroup();

		for (const auto& culture: census)
		{
			if (culture.first == primaryCulture)
				continue;

			const auto& cultureItr = cultureGroupCultures.find(culture.first);
			const auto ratio = static_cast<double>(culture.second) / totalPopulation;
			if (cultureItr != cultureGroupCultures.end())
			{
				// This is a sameGroupCulture
				if (ratio >= sameGroupThreshold)
					acceptedCultures.insert(culture.first);
			}
			else
			{
				if (ratio >= foreignThreshold)
					acceptedCultures.insert(culture.first);
			}
		}

		// Now we look at vic2 cultural union exceptions.
		if (unionTagsMapper.isTagUnionfull(country.first))
		{
			// We'll add all cultures from unions.txt that consider this tag its cultural union.
			for (const auto& culture: culturalUnionMapper->getCulturesForCore(country.first))
			{
				if (culture != primaryCulture)
					acceptedCultures.insert(culture);
			}
		}

		// Do we own any pops of primary culture? If not, swap prim for accepted and fall back.
		if (!census.contains(primaryCulture) || census.at(primaryCulture) == 0)
		{
			acceptedCultures.insert(primaryCulture);
			country.second->setPrimaryCulture("dummy");
		}

		// finally, for colonial nations, we need to ensure their overlord's mutated culture is accepted, to ease
		// cases where minority expulsion created monstrosities.

		if (!country.second->getColonyOverlord().empty())
		{
			const auto& overlordTag = country.second->getColonyOverlord();
			const auto& overlordItr = countries.find(overlordTag);
			if (overlordItr == countries.end())
			{
				Log(LogLevel::Warning) << country.first << " has an invalid overlord: " << overlordTag; // huh
				continue;
			}
			const auto& overlordPrimaryCulture = overlordItr->second->getSourceCountry()->getPrimaryCulture();
			const auto& overlordReligion = overlordItr->second->getSourceCountry()->getReligion();
			const auto& capital = country.second->getSourceCountry()->getCapital();
			const auto& eu4Tag = country.second->getSourceCountry()->getTag();
			const auto& overlordMutatedCulture = cultureMapper.cultureMatch(eu4Regions, overlordPrimaryCulture, overlordReligion, capital, eu4Tag);
			if (overlordMutatedCulture && primaryCulture != *overlordMutatedCulture)
				acceptedCultures.insert(*overlordMutatedCulture);
		}

		country.second->setAcceptedCultures(acceptedCultures);
	}
}

void V2::World::modifyPrimaryAndAcceptedCultures()
{
	// Key to understanding - this entire function is relevant only for extreme edge cases
	// where africans or other minority pops colonized new world and had neocultures generated
	// in large numbers. All the other cultures that have proper mappings for new world
	// will skip the majority of this process.

	// We're strolling through country provinces and registering how much of the
	// population has been swapped with neocultures. This is a fuzzy process because
	// multiple cultures mutate into single neoculture and only in some places, in others
	// they can transform into different base vic2 cultures.
	// We're updating primary/accepted only for significant global neoculture population (>15%).
	for (const auto& country: countries)
	{
		if (country.second->getProvinces().empty())
			continue; // don't disturb the dead

		std::map<std::string, long> census;								// culture, population.
		std::map<std::string, std::string> generatedNeoCultures; // orig culture, neoculture mapping

		// for countries without neocultures, stop wasting time.
		// Yankee, americano or vinlander are NOT neocultures.
		for (const auto& province: country.second->getProvinces())
		{
			if (!province.second->getGeneratedNeoCultures().empty())
			{
				auto tempCultures = province.second->getGeneratedNeoCultures();
				generatedNeoCultures.insert(tempCultures.begin(), tempCultures.end());
			}
		}
		if (generatedNeoCultures.empty())
			continue;

		// do a census
		for (const auto& province: country.second->getProvinces())
		{
			const auto& pops = province.second->getPopsForOutput();
			if (!pops)
				continue;
			for (const auto& pop: pops->second)
			{
				const auto culture = pop->getCulture();
				const auto size = pop->getSize();
				census[culture] += size;
			}
		}

		long totalPopulation = 0;
		for (const auto& entry: census)
			totalPopulation += entry.second;

		// Was any of the original eu4 cultures that mutated into neocultures a source for our current prim/acc cultures?
		auto primEU4Culture = country.second->getEU4PrimaryCulture();
		auto primV2Culture = country.second->getPrimaryCulture();
		auto accV2Cultures = country.second->getAcceptedCultures();

		const auto& primIter = generatedNeoCultures.find(primEU4Culture);
		if (primIter != generatedNeoCultures.end())
		{
			// is this our primary population now? Do we have modified pops overwhelming unmodified ones?
			if (census[generatedNeoCultures[primEU4Culture]] > census[primV2Culture])
			{
				// accept the reality of change. This can also happen if a small motherland integrates a large colony.
				accV2Cultures.insert(primV2Culture);
				primV2Culture = generatedNeoCultures[primEU4Culture];
			}
			else if (census[generatedNeoCultures[primEU4Culture]] > acceptedCultureThresholdsMapper.getSameGroup() * totalPopulation)
			{
				// Well, at least it's an accepted culture now. This is very possible if the motherland
				// assimilated a small colony on conversion.
				accV2Cultures.insert(generatedNeoCultures[primEU4Culture]);
			}
		}
		// Onto accepted cultures. This is simpler because we only add, no need to remove source cultures;
		// This is essentially like adding texans, americano or italoamericano to accepted cultures in usa.
		for (const auto& entry: census)
		{
			for (const auto& genCulture: generatedNeoCultures)
			{
				if (entry.first == genCulture.second) // this is a neoculture.
				{
					if (entry.second > acceptedCultureThresholdsMapper.getSameGroup() * totalPopulation && entry.first != primV2Culture)
					{
						accV2Cultures.insert(entry.first);
					}
				}
			}
		}
		// store and done.
		country.second->setPrimaryCulture(primV2Culture);
		country.second->setAcceptedCultures(accV2Cultures);
	}
}

void V2::World::transcribeNeoCultures()
{
	std::map<std::string, std::string> seenCultures;
	for (const auto& province: provinces | std::views::values)
	{
		auto seenNeoCultures = province->getGeneratedNeoCultures();
		for (const auto& seenNeoCulture: seenNeoCultures | std::views::values)
			seenCultures.emplace(seenNeoCulture, province->getSuperRegion());
	}
	Log(LogLevel::Info) << "\tLocated " << seenCultures.size() << " new species.";
	for (const auto& culture: seenCultures)
	{
		auto workString = culture.first;
		// drop _culture
		auto position = workString.find("_culture");
		workString = workString.substr(0, position);

		position = workString.find("_" + culture.second);
		auto regionBit = culture.second;
		auto cultureBit = workString.substr(0, position);

		auto localizationLine = culture.first + ";";
		auto incLoc = regionLocalizations.getEnglishFor(cultureBit);
		if (incLoc)
			localizationLine += *incLoc + " ";
		incLoc = regionLocalizations.getEnglishFor(regionBit + "_adj");
		if (incLoc)
			localizationLine += *incLoc;
		localizationLine += ";";

		incLoc = regionLocalizations.getFrenchFor(cultureBit);
		if (incLoc)
			localizationLine += *incLoc + " ";
		incLoc = regionLocalizations.getFrenchFor(regionBit + "_adj");
		if (incLoc)
			localizationLine += *incLoc;
		localizationLine += ";";

		incLoc = regionLocalizations.getGermanFor(cultureBit);
		if (incLoc)
			localizationLine += *incLoc + " ";
		incLoc = regionLocalizations.getGermanFor(regionBit + "_adj");
		if (incLoc)
			localizationLine += *incLoc;
		localizationLine += ";;";

		incLoc = regionLocalizations.getSpanishFor(cultureBit);
		if (incLoc)
			localizationLine += *incLoc + " ";
		incLoc = regionLocalizations.getSpanishFor(regionBit + "_adj");
		if (incLoc)
			localizationLine += *incLoc;
		localizationLine += ";;;;;;;;;X";

		neoCultureLocalizations.insert(localizationLine);
	}
}


void V2::World::importProvinces()
{
	const auto provinceFileNames = discoverProvinceFilenames();
	for (const auto& provinceFileName: provinceFileNames)
	{
		if (provinceFileName.extension() != ".txt")
			continue;
		if (provinceFileName.filename().string().find('~') != std::string::npos)
			continue;
		auto newProvince = std::make_shared<Province>(provinceFileName, climateMapper, terrainDataMapper, provinceNameParser, navalBaseMapper);
		provinces.insert(std::make_pair(newProvince->getID(), newProvince));
	}

	if (theConfiguration.getRandomiseRgos())
	{
		shuffleRgos();
	}
}

std::set<std::filesystem::path> V2::World::discoverProvinceFilenames()
{
	std::set<std::filesystem::path> provinceFilenames;
	if (commonItems::DoesFolderExist("blankMod/output/history/provinces"))
	{
		provinceFilenames = commonItems::GetAllFilesInFolderRecursive("blankMod/output/history/provinces");
	}
	if (provinceFilenames.empty())
	{
		provinceFilenames = commonItems::GetAllFilesInFolderRecursive(theConfiguration.getVic2Path() / "history/provinces");
	}

	return provinceFilenames;
}

void V2::World::shuffleRgos()
{
	if (bucketShuffler.empty())
	{
		Log(LogLevel::Warning) << "No valid buckets defined, skipping RGO randomisation.";
		return;
	}

	Log(LogLevel::Info) << "Shuffling RGOs in provinces.";
	for (auto& prov: provinces)
	{
		bucketShuffler.putInBucket(prov.second);
	}
	bucketShuffler.shuffle();
}


void V2::World::importDefaultPops()
{
	totalWorldPopulation = 0;
	std::filesystem::path popsFolder;

	if (theConfiguration.isHybridEnabled())
	{
		popsFolder = theConfiguration.getVic2Path() / "history/pops/1836.1.1";
	}
	else
	{
		popsFolder = "blankMod/output/history/pops/1836.1.1";
	}
	auto filenames = commonItems::GetAllFilesInFolder(popsFolder);

	Log(LogLevel::Info) << "Parsing minority pops mappings";

	for (const auto& filename: filenames)
	{
		importPopsFromFile(filename);
	}
}

void V2::World::importPopsFromFile(const std::filesystem::path& filename)
{
	std::list<int> popProvinces;
	std::filesystem::path popsFolder;

	if (theConfiguration.isHybridEnabled())
	{
		popsFolder = theConfiguration.getVic2Path() / "history/pops/1836.1.1";
	}
	else
	{
		// We are using our own defaults instead of vanilla source because it was modded with cultural minorities.
		popsFolder = "blankMod/output/history/pops/1836.1.1";
	}
	const mappers::PopMapper popMapper(popsFolder / filename);

	for (const auto& [provinceID, popDetails]: popMapper.getProvincePops())
	{
		if (theConfiguration.isGfmEnabled() && !provinces.contains(provinceID)) // GFM lists seas and lakes with no pops.
			continue;
		popProvinces.push_back(provinceID);

		importPopsFromProvince(provinceID, popDetails);
	}
	popRegions.insert(std::make_pair(filename.string(), popProvinces));
}

void V2::World::importPopsFromProvince(const int provinceID, const std::vector<mappers::PopDetails>& popsDetails)
{
	auto provincePopulation = 0;
	auto provinceSlavePopulation = 0;
	std::map<std::string, int> slaveCultures;

	auto province = provinces.find(provinceID);
	if (province == provinces.end())
	{
		Log(LogLevel::Warning) << "Could not find province " << provinceID << " for original pops.";
		return;
	}

	for (const auto& popDetails: popsDetails)
	{
		auto newPop = std::make_shared<Pop>(popDetails);
		if (minorityPopMapper.blankMajorityFromMinority(*newPop))
		{
			// If the pop we loaded had minority elements, their majority elements are now blank.
			// Ie. We've removed yankee from mormons, and we'll fill them later dynamically to become <majority_culture> mormons.
			province->second->addMinorityPop(newPop);
		}
		else if (theConfiguration.isDividedColonies() && newPop->getType() != "slaves" && newPop->getCulture().starts_with("afro_"))
		{
			// The New World of that mod has the same peoples as ours, so its free Black communities are where they were.
			province->second->addMinorityPop(newPop);
		}
		province->second->addVanillaPop(std::make_shared<Pop>(popDetails)); // a copy, as the minority may have parts of it blanked.

		totalWorldPopulation += newPop->getSize();
		provincePopulation += newPop->getSize();
		// With that mod the free ones are minorities, see above.
		if (theConfiguration.isDividedColonies() ? newPop->getType() == "slaves" : newPop->isSlavePop())
			provinceSlavePopulation += newPop->getSize();
		if (newPop->getType() == "slaves")
			slaveCultures[newPop->getCulture()] += newPop->getSize();
	}
	const auto& enslaved = std::ranges::max_element(slaveCultures, {}, [](const auto& entry) {
		return entry.second;
	});
	if (enslaved != slaveCultures.end())
		province->second->setHistoricalSlaves(enslaved->first);

	province->second->setSlaveProportion(1.0 * provinceSlavePopulation / provincePopulation);
}

void V2::World::importPotentialCountries()
{
	potentialCountries.clear();
	dynamicCountries.clear();

	std::ifstream v2CountriesInput;
	std::vector<std::filesystem::path> countriesFiles;
	if (theConfiguration.isHybridEnabled())
	{
		countriesFiles.emplace_back(theConfiguration.getVic2Path() / "common/countries.txt");
		countriesFiles.emplace_back(theConfiguration.getHybridFolder() / "common/countries.txt");
	}
	if (!theConfiguration.isGfmEnabled()) // its list includes those of ours that are any good there.
		countriesFiles.emplace_back("blankMod/output/common/countries.txt");

	for (const auto& countriesFile: countriesFiles)
	{
		v2CountriesInput.open(countriesFile);
		if (!v2CountriesInput.is_open())
			throw std::runtime_error("Could not open " + countriesFile.string() + ". The converter may be corrupted, try downloading it again.");

		auto dynamicSection = false;
		while (!v2CountriesInput.eof())
		{
			std::string line;
			getline(v2CountriesInput, line);

			if (line[0] == '#' || line.size() < 3)
				continue;
			if (line.substr(0, 12) == "dynamic_tags")
			{
				dynamicSection = true;
				continue;
			}
			importPotentialCountry(line, dynamicSection);
		}
		v2CountriesInput.close();
	}
}

void V2::World::importPotentialCountry(const std::string& line, bool dynamicCountry)
{
	auto tag = line.substr(0, 3);


	if (!potentialCountries.contains(tag))
	{
		if (theConfiguration.isHpmEnabled() && (tag == "PAN" || tag == "PHI"))
			return;

		auto newCountry = std::make_shared<Country>(line, dynamicCountry, partyNameMapper, partyTypeMapper);
		potentialCountries.insert(std::make_pair(tag, newCountry));
		if (dynamicCountry && !dynamicCountries.contains(tag))
		{
			dynamicCountries.insert(std::make_pair(tag, newCountry));
		}
	}
}

void V2::World::initializeCultureMappers()
{
	Log(LogLevel::Info) << "Parsing culture mappings.";
	if (theConfiguration.isDividedColoniesIncluded())
		cultureMapper.loadFile(theConfiguration.getConfigurable("DividedColonies/culture_map_included.txt"));
	if (theConfiguration.isDividedColonies())
		cultureMapper.loadFile(theConfiguration.getConfigurable("DividedColonies/culture_map.txt")); // first matching rule wins
	cultureMapper.loadFile(theConfiguration.getConfigurable("culture_map.txt"));

	Log(LogLevel::Info) << "Parsing slave culture mappings.";
	if (theConfiguration.isDividedColonies())
		slaveCultureMapper.loadFile(theConfiguration.getConfigurable("DividedColonies/culture_map_slaves.txt"));
	slaveCultureMapper.loadFile(theConfiguration.getConfigurable("culture_map_slaves.txt"));

	cultureGroupsMapper.initForV2();
}

void V2::World::convertCountries(const EU4::World& sourceWorld, const mappers::IdeaEffectMapper& ideaEffectMapper)
{
	initializeCountries(sourceWorld, ideaEffectMapper);
	Log(LogLevel::Info) << "-> Converting National Values";
	convertNationalValues();
	Log(LogLevel::Info) << "-> Converting Prestige";
	convertPrestige();
	Log(LogLevel::Info) << "-> Adding Potential Countries";
	addAllPotentialCountries();
}

void V2::World::initializeCountries(const EU4::World& sourceWorld, const mappers::IdeaEffectMapper& ideaEffectMapper)
{
	for (const auto& sourceCountry: sourceWorld.getCountries())
	{
		const auto& V2Tag = countryMapper.getV2Tag(sourceCountry.first);
		if (!V2Tag)
			throw std::runtime_error("EU4 tag " + sourceCountry.first + " is unmapped and cannot be converted.");

		auto destCountry = createOrLocateCountry(*V2Tag, *sourceCountry.second);

		destCountry->initFromEU4Country(sourceWorld.getRegions(),
			 sourceCountry.second,
			 techSchoolMapper,
			 cultureMapper,
			 ideaEffectMapper,
			 religionMapper,
			 provinceMapper,
			 governmentMapper,
			 countryMapper);

		countries.insert(std::make_pair(*V2Tag, destCountry));
	}
}

std::shared_ptr<V2::Country> V2::World::createOrLocateCountry(const std::string& V2Tag, const EU4::Country& sourceCountry)
{
	std::shared_ptr<Country> destCountry;

	const auto& potentialCountry = potentialCountries.find(V2Tag);
	if (potentialCountry == potentialCountries.end())
	{
		// Files get ASCII names, both because Vic2 reads them so and because the disk may be of another opinion on accents.
		auto countryFileName = commonItems::normalizeUTF8Path(sourceCountry.getName());
		// Several formables of Divided Colonies share a name, and would share the file.
		if (countryMapper.isModTag(sourceCountry.getTag()))
			countryFileName += " " + V2Tag;
		countryFileName += ".txt";
		destCountry = std::make_shared<Country>(V2Tag, countryFileName, partyNameMapper, partyTypeMapper);
	}
	else
	{
		destCountry = potentialCountry->second;
	}
	return destCountry;
}

bool scoresSorter(const std::pair<std::shared_ptr<V2::Country>, double>& first, const std::pair<std::shared_ptr<V2::Country>, double>& second)
{
	return first.second > second.second;
}

void V2::World::convertNationalValues()
{
	// set national values
	std::list<std::pair<std::shared_ptr<Country>, double>> libertyCountries;
	std::list<std::pair<std::shared_ptr<Country>, double>> equalityCountries;
	std::set<std::shared_ptr<Country>> countriesToSet;
	for (const auto& country: countries)
	{
		auto nvScores = country.second->getNationalValueScores();

		if (nvScores.liberty > nvScores.order)
		{
			libertyCountries.emplace_back(std::make_pair(country.second, nvScores.liberty));
		}
		if (nvScores.equality > nvScores.order && nvScores.equality > nvScores.liberty)
		{
			equalityCountries.emplace_back(std::make_pair(country.second, nvScores.equality));
		}
		countriesToSet.insert(country.second);
	}
	equalityCountries.sort(scoresSorter);

	// hardcoded so 5 countries will get to be equality oriented. Not really worth the trouble to put in a config file.
	auto equalityLeft = MAX_EQUALITY_COUNTRIES;
	for (const auto& equalCountry: equalityCountries)
	{
		if (equalityLeft < 1)
			break;
		const auto& countryToSetItr = countriesToSet.find(equalCountry.first);
		if (countryToSetItr != countriesToSet.end())
		{
			countriesToSet.erase(countryToSetItr);
			equalCountry.first->setNationalValue("nv_equality");
			equalityLeft--;
		}
	}

	// also hardcoded to 20 countries.
	libertyCountries.sort(scoresSorter);
	auto libertyLeft = MAX_LIBERTY_COUNTRIES;
	for (const auto& libertyCountry: libertyCountries)
	{
		if (libertyLeft < 1)
			break;
		const auto& countryToSetItr = countriesToSet.find(libertyCountry.first);
		if (countryToSetItr != countriesToSet.end())
		{
			countriesToSet.erase(countryToSetItr);
			libertyCountry.first->setNationalValue("nv_liberty");
			libertyLeft--;
		}
	}

	// The rest will default anyway.

	// Mod NVs override base game
	if (theConfiguration.isHybridEnabled())
	{
		for (const auto& [unused, country]: countries)
		{
			country->setHpmNationalValues();
		}
	}
}

void V2::World::convertPrestige()
{
	Log(LogLevel::Info) << "-> Setting prestige";

	double highestScore = 0;
	for (const auto& country: countries)
	{
		double score = 0;
		auto srcCountry = country.second->getSourceCountry();
		if (srcCountry)
			score = srcCountry->getScore();
		if (score > highestScore)
			highestScore = score;
	}

	for (const auto& country: countries)
	{
		double score = 0;
		double prestige = 0;
		auto srcCountry = country.second->getSourceCountry();
		if (srcCountry)
			score = srcCountry->getScore();
		if (highestScore > 0)
			prestige = score / highestScore * 50.0;
		country.second->addPrestige(prestige);
	}
}

void V2::World::addAllPotentialCountries()
{
	// ALL potential countries should be output to the file, otherwise some things don't get initialized right when loading Vic2
	for (const auto& potentialCountry: potentialCountries)
	{
		const auto& countryItr = countries.find(potentialCountry.first);
		if (countryItr == countries.end())
		{
			// Note: This is a dead country.
			potentialCountry.second->initFromHistory(unreleasablesMapper, partyNameMapper, partyTypeMapper);
			countries.insert(make_pair(potentialCountry.first, potentialCountry.second));
		}
	}

	// Nations sharing a file would overwrite each other's parties and colors.
	std::set<std::string> usedFiles;
	for (const auto& [tag, country]: countries)
	{
		auto fileName = clipCountryFileName(country->getCommonCountryFile()).string();
		std::ranges::transform(fileName, fileName.begin(), [](const unsigned char ch) {
			return static_cast<char>(std::tolower(ch));
		});
		if (!usedFiles.insert(fileName).second)
			country->setCommonCountryFile(country->getCommonCountryFile().stem().string().substr(0, 70) + " " + tag + ".txt");
	}
}

unsigned int V2::World::countCivilizedNations() const
{
	unsigned int numPotentialGPs = 0;
	for (const auto& country: countries)
	{
		auto states = country.second->getStates();
		if (country.second->isCivilized() && states.size() > 1)
		{
			numPotentialGPs++;
		}
	}

	return numPotentialGPs;
}

void V2::World::convertProvinces(const EU4::World& sourceWorld, const mappers::TechGroupsMapper& techGroupsMapper, const EU4::Regions& eu4Regions)
{
	std::optional<std::string> v2HreTag;
	if (const auto& eu4HreTag = sourceWorld.getShatteredHreTag(); eu4HreTag)
	{
		v2HreTag = countryMapper.getV2Tag(*eu4HreTag);
	}

	for (const auto& province: provinces)
	{
		auto eu4ProvinceNumbers = provinceMapper.getEU4ProvinceNumbers(province.first);

		// This is an override for VN. Province logic there for provinces out of scope (and without mappings) is different.
		// We'll be using default, historical HPM data for those. There will be no determining province ownership or similar.
		// This does assume all provinces *inside* scope are 100% mapped and no errors.
		if (eu4ProvinceNumbers.empty() && theConfiguration.isVN())
		{
			const auto& possibleOwner = province.second->getOwner();
			if (!possibleOwner.empty())
			{
				// do we have a tag that matches this?
				const auto& ownerCountry = countries.find(possibleOwner);
				if (ownerCountry != countries.end())
					ownerCountry->second->addProvince(province.second);
				// if not, it's historically uncolonized and we need not bother.
			}
			continue; // Forget processing, move on to next province.
		}

		if (eu4ProvinceNumbers.empty())
		{
			Log(LogLevel::Warning) << "No mappings found for V2 province " << province.first << " (" << province.second->getName() << ")";
			// We leave it to defaults
			province.second->sterilizeProvince();
			continue;
		}
		if (std::count(eu4ProvinceNumbers.begin(), eu4ProvinceNumbers.end(), 0) > 0)
		{
			Log(LogLevel::Warning) << "Invalid mapping found for V2 province " << province.first << " (" << province.second->getName() << ")";
			// We have a buggy mapping somewhere. Better drop.
			province.second->sterilizeProvince();
			continue;
		}

		auto eu4Owner = determineProvinceOwnership(eu4ProvinceNumbers, sourceWorld);
		if (!eu4Owner)
		{
			// Probably un-colonized province; blank it and leave it to defaults.
			province.second->sterilizeProvince();
			continue;
		}
		// For controller we're FAR less picky. Scroll through the provinces and see if anyone has majority.
		auto eu4Controller = determineProvinceControllership(eu4ProvinceNumbers, sourceWorld);

		// Remap owner to something V2 can understand
		auto possibleOwner = countryMapper.getV2Tag(*eu4Owner);
		if (!possibleOwner)
			throw std::runtime_error("Error mapping EU4 province owner " + *eu4Owner + " to a Vic2 tag! (V2 Province " + std::to_string(province.first) + ")");
		auto owner = *possibleOwner;

		std::string controller;
		auto possibleController = countryMapper.getV2Tag(*eu4Controller);
		if (!possibleController)
			controller = owner; // controller was annexed but not purged from foreign provinces.
		else
			controller = *possibleController;

		province.second->setOwner(owner);
		province.second->setController(controller);

		const auto& ownerCountry = countries.find(owner);
		if (ownerCountry == countries.end())
		{
			Log(LogLevel::Warning) << "Province " << province.first << " owner " << owner << " has no country.";
			continue;
		}
		if (theConfiguration.getAfricaReset() == Configuration::AFRICARESET::ResetAfrica)
		{
			if (africaResetMapper.isTechResettable(techGroupsMapper.getWesternizationFromTechGroup(ownerCountry->second->getSourceCountry()->getTechGroup())))
			{
				auto resetProvince = false;
				// A single match will trip the province into sterilization.
				for (const auto& origProvinceID: eu4ProvinceNumbers)
				{
					const auto& areaName = eu4Regions.getParentAreaName(origProvinceID);
					const auto& regionName = eu4Regions.getParentRegionName(origProvinceID);
					const auto& superRegionName = eu4Regions.getParentSuperRegionName(origProvinceID);
					if (!areaName || !regionName || !superRegionName)
						continue;
					if (africaResetMapper.isRegionResettable(*areaName) || africaResetMapper.isRegionResettable(*regionName) ||
						 africaResetMapper.isRegionResettable(*superRegionName))
						resetProvince = true;
				}
				if (resetProvince)
				{
					province.second->sterilizeProvince();
					continue;
				}
			}
		}

		if (ownerCountry != countries.end())
		{
			ownerCountry->second->addProvince(province.second);
		}

		// Grab the province sources. We're ALLOWING foreign sources so that we get mixed populations on borders.
		std::vector<std::shared_ptr<EU4::Province>> filteredSources;
		for (const auto& eu4provID: eu4ProvinceNumbers)
			filteredSources.emplace_back(sourceWorld.getProvince(eu4provID));

		province.second->convertFromOldProvince(filteredSources,
			 sourceWorld.getCountries(),
			 sourceWorld.getRegions(),
			 cultureMapper,
			 slaveCultureMapper,
			 continentsMapper,
			 religionMapper,
			 countryMapper,
			 provinceMapper,
			 sourceWorld.decentralizedHRE(),
			 v2HreTag);
	}
}

std::optional<std::string> V2::World::determineProvinceOwnership(const std::set<int>& eu4ProvinceNumbers, const EU4::World& sourceWorld) const
{
	// determine ownership by province development.
	std::map<std::string, std::vector<std::shared_ptr<EU4::Province>>> theClaims; // tag, claimed provinces
	std::map<std::string, int> development;													// tag, development
	std::map<std::string, int> tax;																// tag, tax

	for (auto eu4ProvinceID: eu4ProvinceNumbers)
	{
		const auto& eu4province = sourceWorld.getProvince(eu4ProvinceID);
		auto ownerTag = eu4province->getOwnerString();
		if (ownerTag.empty())
			continue; // Don't touch un-colonized provinces.
		theClaims[ownerTag].push_back(eu4province);
		if (development.contains(ownerTag))
			development[ownerTag] += lround(eu4province->getTotalDevelopment());
		else
			development.emplace(ownerTag, lround(eu4province->getTotalDevelopment()));
		if (tax.contains(ownerTag))
			tax[ownerTag] += lround(eu4province->getBaseTax());
		else
			tax.emplace(ownerTag, lround(eu4province->getBaseTax()));
	}
	// Let's see who the lucky winner is.
	std::string winner;
	auto maxDev = 0;
	auto maxTax = 0;
	for (const auto& [tag, share]: development)
	{
		if (share > maxDev)
		{
			winner = tag;
			maxDev = share;
			maxTax = tax[tag];
		}
		if (share == maxDev && tag != winner)
		{
			// We have a tie
			if (tax[tag] > maxTax)
			{
				winner = tag;
				maxTax = tax[tag];
			}
			else if (tax[tag] == maxTax)
			{
				// Shit. Check for core?
				for (const auto& claim: theClaims[tag])
					if (!claim->isTerritorialCore())
					{
						// It's a full core of someone. Might as well take it. Will not resolve further ties, thank you.
						winner = tag;
					}
			}
		}
	}
	if (winner.empty())
		return std::nullopt;
	return std::move(winner);
}

std::optional<std::string> V2::World::determineProvinceControllership(const std::set<int>& eu4ProvinceNumbers, const EU4::World& sourceWorld)
{
	// determine ownership by pure numbers. Errors due to equal numbers can be assigned to war uncertainty and fog of war. *shrug*
	std::map<std::string, std::vector<int>> theClaims; // tag, claimed provinces

	for (auto eu4ProvinceID: eu4ProvinceNumbers)
	{
		const auto& eu4province = sourceWorld.getProvince(eu4ProvinceID);
		auto controllerTag = eu4province->getControllerString();
		if (controllerTag.empty())
			continue; // Don't touch un-colonized provinces.
		theClaims[controllerTag].push_back(eu4ProvinceID);
	}
	// Let's see who the lucky winner is.
	std::string winner;
	unsigned int maxCount = 0;
	for (const auto& tag: theClaims)
	{
		if (tag.second.size() > maxCount)
		{
			maxCount = static_cast<int>(tag.second.size());
			winner = tag.first;
		}
	}
	if (winner.empty())
		return std::nullopt;
	return std::move(winner);
}

void V2::World::setupStates()
{
	std::set<int> provinceInState;

	for (const auto& [provId, province]: provinces)
	{
		auto owner = province->getOwner();
		if (owner.empty() || provinceInState.contains(provId))
		{
			continue;
		}

		// We are breaking states apart according to colonial status. This is so primitives can retain
		// their full states next to colonizers who have colonial provinces in the same state.
		// This ALSO means multiple naval bases within apparently single state.
		auto isColony = province->isColony();
		auto newState = std::make_shared<State>(stateId, province);
		newState->setColonial(isColony);
		stateId++;

		provinceInState.insert(provId);

		auto neighborIds = stateMapper.getAllProvincesInState(provId);
		for (const auto& neighborId: neighborIds)
		{
			auto neighbor = provinces[neighborId];
			if (neighborId != provId && !provinceInState.contains(neighborId) && owner == neighbor->getOwner() && isColony == neighbor->isColony())
			{
				newState->addProvince(neighbor);
				provinceInState.insert(neighborId);
			}
		}
		newState->rebuildNavalBase();
		const auto& iter2 = countries.find(owner);
		if (iter2 != countries.end())
		{
			iter2->second->addState(newState, portProvincesMapper);
		}
	}
}

void V2::World::convertUncivReforms(const EU4::World& sourceWorld, const mappers::TechGroupsMapper& techGroupsMapper)
{
	// tech group
	auto techGroupAlgorithm = CIV_ALGORITHM::newer;
	double topTech = 0;
	auto topInstitutions = 0;
	const auto version18 = GameVersion("1.18.0");

	if (sourceWorld.getVersion() >= version18)
	{
		// Find global max tech and institutions embraced

		for (const auto& country: sourceWorld.getCountries())
		{
			if (country.second->getProvinces().empty())
				continue;
			const auto totalTechs = country.second->getMilTech() + country.second->getAdmTech() + country.second->getDipTech();
			if (totalTechs > topTech)
				topTech = totalTechs;
			const auto currInstitutions = country.second->numEmbracedInstitutions();
			if (currInstitutions > topInstitutions)
				topInstitutions = currInstitutions;
		}
	}
	else
	{
		// Hardcoded for best monolithic experience.
		topTech = 96;
		topInstitutions = 7;
		techGroupAlgorithm = CIV_ALGORITHM::older;
	}

	for (const auto& country: countries)
	{
		country.second->convertUncivReforms(techGroupAlgorithm, topTech, topInstitutions, techGroupsMapper);
	}

	// inherit civilization level for landless countries from their capital's owner
	for (const auto& country: countries)
	{
		if (!country.second->getProvinces().empty())
			continue;
		const auto capitalID = country.second->getCapital();
		if (capitalID == 0)
			continue;
		const auto& capital = getProvince(capitalID);
		std::string capOwnerTag = capital->getOwner();
		std::shared_ptr<Country> capOwner = getCountry(capOwnerTag);
		if (!capOwner)
			continue;
		country.second->convertLandlessReforms(*capOwner);
	}
}

void V2::World::convertTechs()
{
	const helpers::TechValues techValues(countries);

	for (const auto& country: countries)
	{
		if (helpers::TechValues::isValidCountryForTechConversion(*country.second))
		{
			const auto armyScore = techValues.getNormalizedArmyTech(*country.second->getSourceCountry());
			const auto navyScore = techValues.getNormalizedNavyTech(*country.second->getSourceCountry());
			const auto cultureScore = techValues.getNormalizedCultureTech(*country.second->getSourceCountry());
			const auto industryScore = techValues.getNormalizedIndustryTech(*country.second->getSourceCountry());
			const auto commerceScore = techValues.getNormalizedCommerceTech(*country.second->getSourceCountry());
			country.second->setTechs(startingTechMapper, startingInventionMapper, armyScore, navyScore, cultureScore, industryScore, commerceScore);
		}
	}
}


void V2::World::allocateFactories(const EU4::World& sourceWorld)
{
	// determine average production tech
	double admMean = 0;
	auto num = 1;
	double topInstitutions = 0;
	double provinceMean = 0;
	std::map<std::string, double> institutions; // eu4 tag/institutions.

	for (const auto& country: sourceWorld.getCountries())
	{
		if (country.second->getProvinces().empty())
			continue;

		const auto admTech = country.second->getAdmTech();
		const auto provinceTotal = country.second->getProvinces().size();
		admMean += (admTech - admMean) / num;
		provinceMean += (static_cast<double>(provinceTotal) - provinceMean) / num;
		++num;

		const auto currInstitutions = country.second->numEmbracedInstitutions();
		institutions.emplace(country.first, static_cast<double>(currInstitutions));
		if (currInstitutions > topInstitutions)
			topInstitutions = currInstitutions;
	}

	// give all extant civilized nations an industrial score
	std::deque<std::pair<double, std::shared_ptr<Country>>> weightedCountries;
	for (const auto& country: countries)
	{
		if (!country.second->isCivilized())
			continue;

		const auto& sourceCountry = country.second->getSourceCountry();
		if (!sourceCountry)
			continue;
		if (country.second->getProvinces().empty())
			continue;
		if (country.second->getIndustryFactor() <= 0) // ignore countries set to have no industry.
			continue;

		// modified manufactory weight follows diminishing returns curve y = x^(3/4)+log((x^2)/5+1)
		const auto manuCount = sourceCountry->getManufactoryCount();
		const auto manuWeight = pow(manuCount, 0.75) + log1p(static_cast<double>(pow(manuCount, 2)) / 5.0);
		const auto manuDensity = sourceCountry->getManufactoryDensity();

		auto industryWeight = (sourceCountry->getAdmTech() - admMean) * 5; // above-average admin
		industryWeight += manuWeight * manuDensity;								 // many and dense manufactories
		if (country.second->getSourceCountry() && institutions.contains(country.second->getSourceCountry()->getTag()))
			industryWeight += (institutions[country.second->getSourceCountry()->getTag()] - topInstitutions) * 10.0; // not lagging in institutions
		industryWeight += (static_cast<double>(country.second->getProvinces().size()) - provinceMean) / 10;			// above-average country size.
		industryWeight *= country.second->getIndustryFactor();

		// having one manufactory and average tech is not enough; you must have more than one, or above-average tech
		if (industryWeight > 1.0)
		{
			weightedCountries.emplace_back(std::pair<double, std::shared_ptr<Country>>(industryWeight, country.second));
		}
	}

	if (weightedCountries.empty())
	{
		Log(LogLevel::Warning) << "No countries are able to accept factories? What's the state of tech in this world?";
		return;
	}

	sort(weightedCountries.begin(),
		 weightedCountries.end(),
		 [](const std::pair<double, std::shared_ptr<Country>>& country1, const std::pair<double, std::shared_ptr<Country>>& country2) {
			 return country1.first > country2.first;
		 });

	// allow a maximum of 15 (plus any tied at fifteenth place) countries to receive factories
	std::deque<std::pair<double, std::shared_ptr<Country>>> restrictCountries;
	auto threshold = 1.0;
	auto totalIndWeight = 0.0;
	for (const auto& country: weightedCountries)
	{
		if (restrictCountries.size() > 15 && country.first < threshold - FLT_EPSILON)
			break;

		restrictCountries.push_back(country); // preserve sort
		totalIndWeight += country.first;
		threshold = country.first;
	}

	if (totalIndWeight == 0.0)
	{
		Log(LogLevel::Warning) << "No factories for anyone! Industry levels are too unified - are you converting a starting date?";
		return;
	}

	weightedCountries.swap(restrictCountries);

	// remove nations that won't have enough industrial score for even one factory
	auto factoryList = factoryTypeMapper.buildFactories();
	while (lround(weightedCountries.begin()->first / totalIndWeight * static_cast<double>(factoryList.size())) < 1.0)
	{
		weightedCountries.pop_front();
		if (weightedCountries.empty())
		{
			Log(LogLevel::Warning) << "These are all primitives! No factories for anyone!";
			return;
		}
	}

	// determine how many factories each eligible nation gets
	std::vector<std::pair<int, std::shared_ptr<Country>>> factoryCounts;
	for (const auto& country: weightedCountries)
	{
		int factories = lround(country.first / totalIndWeight * static_cast<double>(factoryList.size()));
		factoryCounts.emplace_back(std::pair<int, std::shared_ptr<Country>>(factories, country.second));
	}

	// allocate the factories
	auto lastReceptiveCountry = factoryCounts.end()--;
	auto citr = factoryCounts.begin();
	while (!factoryList.empty())
	{
		auto accepted = false;
		if (citr->first > 0) // can take more factories
		{
			for (auto qitr = factoryList.begin(); qitr != factoryList.end(); ++qitr)
			{
				if (citr->second->addFactory(*qitr))
				{
					--(citr->first);
					lastReceptiveCountry = citr;
					accepted = true;
					factoryList.erase(qitr);
					break;
				}
			}
		}
		if (!accepted && citr == lastReceptiveCountry)
		{
			break;
		}
		if (++citr == factoryCounts.end())
		{
			citr = factoryCounts.begin(); // loop around to beginning
		}
	}
}

void V2::World::setupPops(const EU4::World& sourceWorld)
{
	const auto my_totalWorldPopulation = totalWorldPopulation; // Extreme will redistribute vanilla pops.
	auto totalProvinceWeight = 0.0;
	for (const auto& [countryID, country]: countries)
		for (const auto& [provinceID, province]: country->getProvinces())
			totalProvinceWeight += province->getProvinceWeight();
	const auto popWeightRatio = my_totalWorldPopulation / totalProvinceWeight; // This is relevant only for extreme reshaping.
	mappers::CustomPopShaping popMapper;													// For Custom Pop Shaping

	CIV_ALGORITHM popAlgorithm;
	const auto version12 = GameVersion("1.12.0");
	if (sourceWorld.getVersion() >= version12)
	{
		popAlgorithm = CIV_ALGORITHM::newer;
	}
	else
	{
		popAlgorithm = CIV_ALGORITHM::older;
	}

	if (theConfiguration.getPopShaping() == Configuration::POPSHAPES::Custom)
	{
		popMapper.loadFile(theConfiguration.getConfigurable("pop_shaping.txt"));
	}
	for (const auto& country: countries)
		country.second->setupPops(popWeightRatio, popAlgorithm, provinceMapper, popMapper);

	Log(LogLevel::Info) << "Vanilla world population: " << totalWorldPopulation;
	if (theConfiguration.getPopShaping() == Configuration::POPSHAPES::Extreme || theConfiguration.getPopShaping() == Configuration::POPSHAPES::Custom)
	{
		Log(LogLevel::Info) << "\tTotal world weight sum: " << totalProvinceWeight << " (dev + buildings)";
		Log(LogLevel::Info) << "\tPopulation per weight point is: " << my_totalWorldPopulation << " / " << totalProvinceWeight << " = " << popWeightRatio;
	}
	long newTotalPopulation = 0;
	for (const auto& province: provinces)
		newTotalPopulation += province.second->getTotalPopulation();
	Log(LogLevel::Info) << "New total world population: " << newTotalPopulation;
}

void V2::World::addUnions(bool hreDecentralized, const std::shared_ptr<Country>& emperor)
{
	if (theConfiguration.getCoreHandling() == Configuration::COREHANDLES::DropAll)
		return;

	Log(LogLevel::Info) << "Distributing national and cultural union cores.";
	std::shared_ptr<mappers::CultureGroup> emperorCultureGroup;
	if (emperor)
		emperorCultureGroup = cultureGroupsMapper.getGroupForCulture(emperor->getPrimaryCulture());

	for (const auto& province: provinces)
	{
		if (theConfiguration.isVN() && province.second->getEU4IDs().empty())
			continue; // Don't touch OOS VN provinces.
		if (!province.second->wasColony())
		{
			auto cultures = province.second->getCulturesOverThreshold(0.5);
			for (const auto& culture: cultures)
			{
				auto unionCores = culturalUnionMapper->getCoresForCulture(culture);
				auto nationalCores = culturalNationalitiesMapper->getCoresForCulture(culture);
				if (hreDecentralized && emperor && emperorCultureGroup && emperorCultureGroup->containsCulture(culture))
					unionCores.clear();

				switch (theConfiguration.getCoreHandling())
				{
					case Configuration::COREHANDLES::DropNational:
						for (const auto& core: unionCores)
							province.second->addCore(core);
						break;
					case Configuration::COREHANDLES::DropUnions:
						for (const auto& core: nationalCores)
							province.second->addCore(core);
						break;
					case Configuration::COREHANDLES::DropNone:
						for (const auto& core: unionCores)
							province.second->addCore(core);
						for (const auto& core: nationalCores)
							province.second->addCore(core);
						break;
					case Configuration::COREHANDLES::DropAll:
						break;
				}
			}
		}
	}
}

void V2::World::decentralizeHRE(bool hreDecentralized, const std::shared_ptr<Country>& emperor)
{
	if (hreDecentralized && emperor)
		cultureGroupsMapper.getGroupForCulture(emperor->getPrimaryCulture())->clearUnionTag();
}

std::shared_ptr<V2::Country> V2::World::getHreEmperor() const
{
	for (const auto& [unused, country]: countries)
	{
		if (country->isEmperorHRE())
			return country;
	}
	return nullptr;
}


void V2::World::convertArmies()
{
	// convert leaders and armies
	for (const auto& country: countries)
	{
		country.second->convertLeaders(leaderTraitMapper);
		country.second->convertArmies(regimentCostsMapper, provinces, portProvincesMapper, provinceMapper);
	}
}

void V2::World::convertWars(const EU4::World& sourceWorld)
{
	for (const auto& eu4War: sourceWorld.getWars())
	{
		War newWar;
		if (newWar.loadWar(eu4War, warGoalMapper, provinceMapper, countryMapper, countries))
		{
			wars.push_back(newWar);
		}
		else
		{
			Log(LogLevel::Warning) << "Failed to transcribe war: " << eu4War.getName();
		}
	}
}

void V2::World::output(const commonItems::ConverterVersion& converterVersion, const EU4::EU4Localization& localization) const
{
	std::filesystem::create_directories("output");
	Log(LogLevel::Progress) << "80 %";

	Log(LogLevel::Info) << "<- Copying Mod Template";
	std::filesystem::copy("blankMod/output", "output/output", std::filesystem::copy_options::recursive);
	Log(LogLevel::Progress) << "81 %";

	Log(LogLevel::Info) << "<- Moving Mod Template >> " << theConfiguration.getOutputName().string();
	std::filesystem::rename("output/output", "output" / theConfiguration.getOutputName());
	Log(LogLevel::Progress) << "82 %";

	Log(LogLevel::Info) << "<- Crafting .mod File";
	createModFile();
	Log(LogLevel::Progress) << "83 %";

	// Record converter version
	Log(LogLevel::Info) << "<- Writing version";
	outputVersion(converterVersion);
	Log(LogLevel::Progress) << "84 %";

	// Update bookmark starting dates
	Log(LogLevel::Info) << "<- Updating bookmarks";
	modifyDefines();
	Log(LogLevel::Progress) << "85 %";

	// Create common\countries path.
	// Output common\countries.txt
	Log(LogLevel::Info) << "<- Creating countries.txt";
	outputCommonCountries();
	Log(LogLevel::Progress) << "87 %";

	// Create flags for all new countries.
	Log(LogLevel::Info) << "-> Creating Flags";
	Flags flags;
	Log(LogLevel::Progress) << "88 %";

	Log(LogLevel::Info) << "-> Setting Flags";
	flags.setV2Tags(countries, countryMapper);
	Log(LogLevel::Progress) << "89 %";

	Log(LogLevel::Info) << "<- Writing Flags";
	flags.output();
	Log(LogLevel::Progress) << "90 %";

	// Create localizations for all new countries. We don't actually know the names yet so we just use the tags as the names.
	Log(LogLevel::Info) << "<- Writing Localisation Text";
	outputLocalisation(localization);
	Log(LogLevel::Progress) << "91 %";

	Log(LogLevel::Info) << "<- Writing Provinces";
	outputProvinces();
	Log(LogLevel::Progress) << "92 %";

	Log(LogLevel::Info) << "<- Writing Countries";
	outputCountries();
	Log(LogLevel::Progress) << "93 %";

	Log(LogLevel::Info) << "<- Writing Diplomacy";
	diplomacy.output();
	Log(LogLevel::Progress) << "94 %";

	Log(LogLevel::Info) << "<- Writing Armed and Unarmed Conflicts";
	outputWars();
	Log(LogLevel::Progress) << "95 %";

	Log(LogLevel::Info) << "<- Writing Culture Definitions";
	outputCultures();
	Log(LogLevel::Progress) << "96 %";

	Log(LogLevel::Info) << "<- Writing Religion Definitions";
	outputReligions();

	Log(LogLevel::Info) << "<- Writing Pops";
	outputPops();
	Log(LogLevel::Progress) << "97 %";

	Log(LogLevel::Info) << "<- Sending Botanical Expedition";
	outputHistory();
	Log(LogLevel::Progress) << "98 %";

	Log(LogLevel::Info) << "<- Writing Treatise on the Origins of Invasive Fauna";
	outputNeoCultures();
	Log(LogLevel::Progress) << "99 %";

	Log(LogLevel::Info) << "<- Writing dynamically created content";
	outputDynamicContent();

	if (theConfiguration.isGfmEnabled())
	{
		copyGfmFiles();
		outputGTFO(countries);
		outputReturnCores(countries);
		Log(LogLevel::Notice) << "GFM Hybrid created. Do NOT enable GFM in Vic2 launcher, just this mod.";
	}
	else if (!theConfiguration.isHybridEnabled())
	{
		copyAmericanRepublic();
	}
	else if (theConfiguration.isHpmEnabled())
	{
		copyHpmFiles();
		outputGTFO(countries);
		outputReturnCores(countries);
		Log(LogLevel::Notice) << "HPM Hybrid created. Do NOT enable HPM in Vic2 launcher, just this mod.";
	}

	hideVanillaHistory();
	outputModNames(localization);

	// verify countries got written
	Log(LogLevel::Info) << "-> Verifying All Countries Written";
	verifyCountriesWritten();
}

void V2::World::outputNeoCultures() const
{
	std::ofstream output("output" / theConfiguration.getOutputName() / "localisation/0_Neocultures.csv");
	if (!output.is_open())
		throw std::runtime_error("Could not create neocultures file!");

	output << "KEY;ENGLISH;FRENCH;GERMAN;POLISH;SPANISH;ITALIAN;HUNGARIAN;CZECH;HUNGARIAN;DUTCH;PORTUGUESE;RUSSIAN;FINNISH;X\n";
	for (const auto& line: neoCultureLocalizations)
	{
		output << line << "\n";
	}
	output.close();
}


void V2::World::transcribeHistoricalData()
{
	std::vector<std::pair<std::string, EU4::HistoricalEntry>> transcribedData;
	for (const auto& entry: historicalData)
	{
		const auto& possibleTag = countryMapper.getV2Tag(entry.first);
		if (possibleTag)
			transcribedData.emplace_back(std::make_pair(*possibleTag, entry.second));
	}
	historicalData.swap(transcribedData);
}

void V2::World::outputHistory() const
{
	std::ofstream output("output" / theConfiguration.getOutputName() / "common/botanical_expedition.txt");
	if (!output.is_open())
	{
		throw std::runtime_error("Could not send botanical expedition output/" + theConfiguration.getOutputName().string() +
										 "/common/botanical_expedition.txt - " + commonItems::GetLastErrorString());
	}
	output << historicalData;
	output.close();
}

void V2::World::outputCultures() const
{
	std::ofstream output("output" / theConfiguration.getOutputName() / "common/cultures.txt");
	if (!output.is_open())
	{
		throw std::runtime_error("Could not create cultures file at output/" + theConfiguration.getOutputName().string() + "/common/cultures.txt - " +
										 commonItems::GetLastErrorString());
	}
	output << cultureGroupsMapper;
	output.close();
}


void V2::World::outputReligions() const
{
	std::ofstream output("output" / theConfiguration.getOutputName() / "common/religion.txt");
	if (!output.is_open())
	{
		throw std::runtime_error("Could not create religions file at output/" + theConfiguration.getOutputName().string() + "/common/religion.txt - " +
										 commonItems::GetLastErrorString());
	}
	output << religiousGroupsMapper;
	output.close();
}


void V2::World::outputWars() const
{
	std::filesystem::create_directories("output" / theConfiguration.getOutputName() / "history/wars");
	for (const auto& war: wars)
	{
		const auto& filename = war.generateFileName();
		std::ofstream output("output" / theConfiguration.getOutputName() / "history/wars" / filename);
		if (!output.is_open())
		{
			throw std::runtime_error("Could not create wars file output/" + theConfiguration.getOutputName().string() + "/history/wars/" + filename + " - " +
											 commonItems::GetLastErrorString());
		}
		output << war;
		output.close();
	}
}

void V2::World::outputVersion(const commonItems::ConverterVersion& converterVersion)
{
	std::ofstream output("output" / theConfiguration.getOutputName() / "eu4tov2_version.txt");
	if (!output.is_open())
		throw std::runtime_error("Error writing version file! Is the output folder writable?");
	output << converterVersion;
	output.close();
}

void V2::World::outputCommonCountries() const
{
	std::ofstream output("output" / theConfiguration.getOutputName() / "common/countries.txt");
	if (!output.is_open())
		throw std::runtime_error("Could not create countries file!");

	for (const auto& country: countries)
	{
		const auto& dynamic = dynamicCountries.find(country.first);
		// First output all regular countries, order matters!
		if (dynamic == dynamicCountries.end())
		{
			output << country.first << " = \"countries/" << clipCountryFileName(country.second->getCommonCountryFile()).string() << "\"\n";
		}
	}
	output << "\n";
	output << "##HoD Dominions\n";
	output << "dynamic_tags = yes # any tags after this is considered dynamic dominions\n";
	for (const auto& country: dynamicCountries)
	{
		output << country.first << " = \"countries/" << clipCountryFileName(country.second->getCommonCountryFile()).string() << "\"\n";
	}
	output.close();
}

void V2::World::outputLocalisation(const EU4::EU4Localization& localization) const
{
	std::filesystem::create_directories("output" / theConfiguration.getOutputName() / "history/countries");
	std::filesystem::create_directories("output" / theConfiguration.getOutputName() / "history/units");

	Log(LogLevel::Info) << "<- Writing Localization Names";
	auto localisationPath = "output" / theConfiguration.getOutputName() / "localisation";
	std::filesystem::create_directories(localisationPath);

	std::ofstream output(localisationPath / "0_Names.csv", std::ofstream::app);
	if (!output.is_open())
		throw std::runtime_error("Could not update localization text file.");

	for (const auto& country: countries)
	{
		if (country.second->isNewCountry())
		{
			output << country.second->getLocalisation();
		}
	}
	output.close();

	Log(LogLevel::Info) << "<- Writing Province Localizations";
	output.open(localisationPath / "0_ProvinceNames.csv");
	if (!output.is_open())
		throw std::runtime_error("Could not write province localizations.");
	for (const auto& [provinceID, name]: localizedProvinces)
	{
		output << "PROV" << provinceID << ";";
		for (auto i = 0; i < 13; i++)
			output << commonItems::convertUTF8ToWin1252(name) << ";";
		output << "x\n";
	}
	output.close();

	Log(LogLevel::Info) << "<- Writing Mutated Fauna";
	output.open(localisationPath / "0_Dyncultures.csv");
	if (!output.is_open())
		throw std::runtime_error("Could not write dynculture localizations.");
	output << "KEY;ENGLISH;FRENCH;GERMAN;POLISH;SPANISH;ITALIAN;HUNGARIAN;CZECH;HUNGARIAN;DUTCH;PORTUGUESE;RUSSIAN;FINNISH;X\n";
	for (const auto& dynCulture: cultureGroupsMapper.getDynamicCultureNames())
	{
		auto locName = localization.getText(dynCulture, "english"); // all fields are always the same in all languages for dyncultures.
		if (!locName)
			locName = "Name Missing"; // if it's not there, where the hell is it...
		output << dynCulture << ";";
		for (auto i = 0; i < 13; i++)
			output << *locName << ";";
		output << "x\n";
	}
	output.close();
}

// A country that a mod renamed in EU4 (France as Neustria) keeps that name, even when Vic2 or the hybrid's mod has its own for the tag.
void V2::World::outputModNames(const EU4::EU4Localization& localization) const
{
	const auto localisationPath = "output" / theConfiguration.getOutputName() / "localisation";
	const auto files = commonItems::GetAllFilesInFolder(localisationPath); // sorted by name, and Vic2 keeps the first text it finds

	std::map<std::string, std::string> presentNames;
	for (const auto& file: files)
	{
		std::ifstream in(localisationPath / file);
		std::string line;
		while (std::getline(in, line))
		{
			if (line.size() > 4 && line[3] == ';')
				presentNames.emplace(line.substr(0, 3), line.substr(4, line.find(';', 4) - 4));
		}
	}

	const auto withoutArticle = [](const std::string& name) {
		return name.starts_with("The ") || name.starts_with("the ") ? name.substr(4) : name;
	};
	std::set<std::string> renamed;
	std::stringstream names;
	for (const auto& [tag, country]: countries)
	{
		const auto& source = country->getSourceCountry();
		if (!source || country->getProvinces().empty() || !localization.isNamedByMod(source->getTag()))
			continue;
		const auto name = Localisation::convert(country->getLocalisation().getLocalName());
		if (const auto present = presentNames.find(tag);
			 name.empty() || (present != presentNames.end() && withoutArticle(present->second) == withoutArticle(name)))
			continue;
		renamed.insert(tag);
		country->getLocalisation().outputNames(names);
	}
	if (renamed.empty())
		return;

	// The names under each government go too, or a republic would be the French one again.
	std::set<std::string> governments;
	std::ifstream governmentsFile(localisationPath.parent_path() / "common/governments.txt");
	std::string line;
	while (std::getline(governmentsFile, line))
	{
		if (const auto nameEnd = line.find_first_of(" =\t"); nameEnd != std::string::npos && nameEnd > 0 && line.find('{') != std::string::npos)
			governments.insert(line.substr(0, nameEnd));
	}
	const auto isReplaced = [&](const std::string& key) {
		if (key.size() < 3 || !renamed.contains(key.substr(0, 3)))
			return false;
		return key.size() == 3 || key.substr(3) == "_ADJ" || (key[3] == '_' && governments.contains(key.substr(4)));
	};
	for (const auto& file: files)
	{
		std::ifstream in(localisationPath / file, std::ios::binary);
		std::string kept;
		auto dropped = false;
		while (std::getline(in, line))
		{
			if (isReplaced(line.substr(0, line.find(';'))))
			{
				dropped = true;
				continue;
			}
			kept += line;
			if (!in.eof())
				kept += '\n';
		}
		in.close();
		if (dropped)
			std::ofstream(localisationPath / file, std::ios::binary) << kept;
	}
	std::ofstream output(localisationPath / "0_Names.csv", std::ofstream::app);
	if (!output.is_open())
		throw std::runtime_error("Could not update 0_Names.csv!");
	output << names.str();
	Log(LogLevel::Info) << "<> " << renamed.size() << " countries keep the names that mods gave them.";
}

void V2::World::outputProvinces() const
{
	std::filesystem::create_directories("output" / theConfiguration.getOutputName() / "history/provinces");
	for (const auto& province: provinces)
	{
		auto filename = province.second->getFilename();
		auto path = filename.parent_path();
		std::filesystem::create_directories("output" / theConfiguration.getOutputName() / "history/provinces" / path);

		// VN override. Can we copy over original province files? This is relevant out of scope where those provinces carry factories we know nothing about.
		bool fileDone = false;
		if (theConfiguration.isVN())
		{
			if (provinceMapper.getEU4ProvinceNumbers(province.first).empty() && !vnColonialMapper.isProvinceVNColonial(province.first))
			{
				auto filePath = theConfiguration.getVic2Path() / "history/provinces" / filename;
				if (commonItems::DoesFileExist(filePath))
				{
					std::filesystem::copy_file(filePath, "output" / theConfiguration.getOutputName() / "history/provinces" / filename);
					fileDone = true;
				}
			}
		}

		if (!fileDone)
		{
			std::ofstream output("output" / theConfiguration.getOutputName() / "history/provinces" / filename);
			if (!output.is_open())
			{
				throw std::runtime_error("Could not create province history file output/" + theConfiguration.getOutputName().string() + "/history/provinces/" +
												 filename.string() + " - " + commonItems::GetLastErrorString());
			}
			output << *province.second;
			output.close();
		}
	}
}

void V2::World::outputCountries() const
{
	for (const auto& country: countries)
	{
		// VN override: for extant countries outside VN scope we'll not be outputting anything, but copying over HPM defaults.
		// since success isn't guaranteed, we'll retain option for manual dump.

		bool commonsDone = false;
		bool historyDone = false;
		bool oobDone = false;

		if (theConfiguration.isVN())
		{
			if (country.second->isCountryOutsideVNScope(provinceMapper))
			{
				auto filePath = theConfiguration.getVic2Path() / "history/countries" / clipCountryFileName(country.second->getFilename());
				auto outPath = "output" / theConfiguration.getOutputName() / "history/countries" / clipCountryFileName(country.second->getFilename());
				if (commonItems::DoesFileExist(filePath))
				{
					std::filesystem::copy_file(filePath, outPath, std::filesystem::copy_options::overwrite_existing);
					commonsDone = true;
				}

				filePath = theConfiguration.getVic2Path() / "common/countries" / clipCountryFileName(country.second->getCommonCountryFile());
				outPath = "output" / theConfiguration.getOutputName() / "common/countries" / clipCountryFileName(country.second->getCommonCountryFile());
				if (commonItems::DoesFileExist(filePath))
				{
					std::filesystem::copy_file(filePath, outPath, std::filesystem::copy_options::overwrite_existing);
					historyDone = true;
				}

				filePath = theConfiguration.getVic2Path() / "history/units" / (country.first + "_OOB.txt");
				outPath = "output" / theConfiguration.getOutputName() / "history/units" / (country.first + "_OOB.txt");
				if (commonItems::DoesFileExist(filePath))
				{
					std::filesystem::copy_file(filePath, outPath, std::filesystem::copy_options::overwrite_existing);
					oobDone = true;
				}
			}
		}

		// Country file
		if (!country.second->isDynamicCountry() && !historyDone)
		{
			std::ofstream output("output" / theConfiguration.getOutputName() / "history/countries" / clipCountryFileName(country.second->getFilename()));
			if (!output.is_open())
				throw std::runtime_error("Could not create country history file " + clipCountryFileName(country.second->getFilename()).string());
			output << *country.second;
			output.close();
		}

		// commons file
		if (!commonsDone)
		{
			std::ofstream commons("output" / theConfiguration.getOutputName() / "common/countries" / clipCountryFileName(country.second->getCommonCountryFile()));
			if (!commons.is_open())
				throw std::runtime_error("Could not open output/" + theConfiguration.getOutputName().string() + "/common/countries/" +
												 clipCountryFileName(country.second->getCommonCountryFile()).string());
			country.second->outputCommons(commons);
			commons.close();
		}

		// OOB
		if (!oobDone)
		{
			std::ofstream output("output" / theConfiguration.getOutputName() / "history/units" / (country.first + "_OOB.txt"));
			if (!output.is_open())
				throw std::runtime_error("Could not create OOB file " + country.first + "_OOB.txt");
			country.second->outputOOB(output);
			output.close();
		}
	}
}

void V2::World::modifyDefines() const
{
	auto potentialGPs = countCivilizedNations();
	std::string startDate = "<STARTDATE>";
	std::string numGPs = "GREAT_NATIONS_COUNT = 8";
	std::ostringstream incomingDefines, incomingBookmarks;

	// Edit starting date in defines + adjust GP count if needed
	if (theConfiguration.isHybridEnabled())
	{
		bool definesRemoved = std::filesystem::remove("output" / theConfiguration.getOutputName() / "common/defines.lua");
		if (definesRemoved)
			std::filesystem::copy_file(theConfiguration.getHybridFolder() / "common/defines.lua", "output" / theConfiguration.getOutputName() / "common/defines.lua");
		else
			throw std::runtime_error("Could not replace defines.lua");
	}
	std::ifstream defines_lua("output" / theConfiguration.getOutputName() / "common/defines.lua");
	incomingDefines << defines_lua.rdbuf();
	defines_lua.close();
	auto strDefines = incomingDefines.str();
	auto pos1 = strDefines.find(startDate);
	strDefines.replace(pos1, startDate.length(), theConfiguration.getLastEU4Date().toString());

	if (potentialGPs < 8)
	{
		auto posGPs = strDefines.find(numGPs);
		auto replacementGPs = "GREAT_NATIONS_COUNT = " + std::to_string(potentialGPs);
		strDefines.replace(posGPs, numGPs.length(), replacementGPs);
	}

	std::ofstream out_defines_lua("output" / theConfiguration.getOutputName() / "common/defines.lua");
	out_defines_lua << strDefines;
	out_defines_lua.close();

	// Edit bookmark start
	std::ifstream bookmarks_txt("output" / theConfiguration.getOutputName() / "common/bookmarks.txt");
	incomingBookmarks << bookmarks_txt.rdbuf();
	bookmarks_txt.close();
	auto strBookmarks = incomingBookmarks.str();
	auto pos2 = strBookmarks.find(startDate);
	strBookmarks.replace(pos2, startDate.length(), theConfiguration.getLastEU4Date().toString());
	std::ofstream out_bookmarks_txt("output" / theConfiguration.getOutputName() / "common/bookmarks.txt");
	out_bookmarks_txt << strBookmarks;
	out_bookmarks_txt.close();
}

void V2::World::verifyCountriesWritten() const
{
	std::ifstream v2CountriesInput;
	v2CountriesInput.open("output" / theConfiguration.getOutputName() / "common/countries.txt");
	if (!v2CountriesInput.is_open())
		throw std::runtime_error("Could not open countries.txt");

	while (!v2CountriesInput.eof())
	{
		std::string line;
		getline(v2CountriesInput, line);

		if (line[0] == '#' || line.size() < 3)
			continue;
		if (line.substr(0, 12) == "dynamic_tags")
			continue;

		std::string countryFileName;
		const auto start = line.find_first_of('/');
		const auto size = line.find_last_of('\"') - start - 1;
		countryFileName = line.substr(start + 1, size);

		if (commonItems::DoesFileExist("output" / theConfiguration.getOutputName() / "common/countries" / countryFileName))
		{
			continue;
		}
		if (commonItems::DoesFileExist(theConfiguration.getVic2Path() / "common/countries" / countryFileName))
		{
			continue;
		}
		Log(LogLevel::Warning) << "common/countries/" << countryFileName << " does not exists. This will likely crash Victoria 2.";
	}
	v2CountriesInput.close();
}

void V2::World::createModFile() const
{
	std::ofstream output("output" / std::filesystem::path(theConfiguration.getOutputName().string() + ".mod"));
	if (!output.is_open())
		throw std::runtime_error("Could not create " + theConfiguration.getOutputName().string() + ".mod");
	Log(LogLevel::Info) << "\t-> Writing to: "
							  << "output/" + theConfiguration.getOutputName().string() + ".mod";
	output << modFile;
	output.close();
}

void V2::World::outputPops() const
{
	for (const auto& popRegion: popRegions)
	{
		std::ofstream popsFile;
		popsFile.open("output" / theConfiguration.getOutputName() / "history/pops/1836.1.1" / popRegion.first);
		if (!popsFile.is_open())
		{
			throw std::runtime_error(
				 "Could not create pops file output/" + theConfiguration.getOutputName().string() + "/history/pops/1836.1.1/" + popRegion.first);
		}

		for (auto provinceNumber: popRegion.second)
		{
			const auto& provItr = provinces.find(provinceNumber);
			if (provItr != provinces.end())
			{
				popsFile << provItr->second->getPopsForOutput();
			}
			else
			{
				Log(LogLevel::Error) << "Could not find province " << provinceNumber << " while outputing pops!";
			}
		}
	}
}

std::shared_ptr<V2::Province> V2::World::getProvince(const int provID) const
{
	const auto& provinceItr = provinces.find(provID);
	return provinceItr != provinces.end() ? provinceItr->second : nullptr;
}

std::shared_ptr<V2::Country> V2::World::getCountry(const std::string& tag) const
{
	const auto& countryItr = countries.find(tag);
	return (countryItr != countries.end()) ? countryItr->second : nullptr;
}

std::filesystem::path V2::World::clipCountryFileName(const std::filesystem::path& incoming) const
{
	if (incoming.string().size() <= 80)
		return incoming;
	else
		return std::filesystem::path(incoming.stem().string().substr(0, 76) + ".txt");
}

void V2::World::hideVanillaHistory() const
{
	/* Vic2 reads vanilla's history alongside ours regardless of what the .mod file says, unless we have a file with the very same path.
	 * Provinces read twice with two different owners crash the game, and vanilla's wars would start in saves from before 1836.
	 */
	namespace fs = std::filesystem;
	const auto& vanilla = (theConfiguration.isHybridEnabled() ? theConfiguration.getVanillaVic2Path() : theConfiguration.getVic2Path()) / "history";
	const auto& ours = "output" / theConfiguration.getOutputName() / "history";
	const auto toLower = [](std::string text) {
		std::transform(text.begin(), text.end(), text.begin(), [](const unsigned char ch) {
			return static_cast<char>(std::tolower(ch));
		});
		return text;
	};

	std::set<std::string> ourPaths;
	std::map<int, fs::path> ourProvinces;
	for (const auto& folder: {ours / "provinces", ours / "wars"})
	{
		if (!commonItems::DoesFolderExist(folder))
			continue;
		for (const auto& entry: fs::recursive_directory_iterator(folder))
		{
			if (!entry.is_regular_file())
				continue;
			ourPaths.insert(toLower(entry.path().lexically_relative(ours).generic_string()));
			if (const auto name = entry.path().filename().string(); std::isdigit(static_cast<unsigned char>(name[0])))
				ourProvinces.emplace(std::stoi(name), entry.path());
		}
	}

	for (const auto* folder: {"provinces", "wars"})
	{
		if (!commonItems::DoesFolderExist(vanilla / folder))
			continue;
		for (const auto& entry: fs::recursive_directory_iterator(vanilla / folder))
		{
			const auto path = entry.path().lexically_relative(vanilla);
			if (!entry.is_regular_file() || entry.path().extension() != ".txt" || ourPaths.contains(toLower(path.generic_string())))
				continue;
			fs::create_directories((ours / path).parent_path());
			const auto name = path.filename().string();
			const auto province = std::isdigit(static_cast<unsigned char>(name[0])) ? ourProvinces.find(std::stoi(name)) : ourProvinces.end();
			if (province != ourProvinces.end())
				fs::copy_file(province->second, ours / path, fs::copy_options::overwrite_existing);
			else if (folder == std::string("wars"))
			{
				// An empty file would be a war without any goals, and those crash the game. A war of the far future is fine.
				std::ifstream vanillaFile(entry.path());
				std::stringstream content;
				content << vanillaFile.rdbuf();
				std::ofstream(ours / path) << std::regex_replace(content.str(), std::regex(R"(\b1(\d{3}\.\d+\.\d+))"), "2$1");
			}
		}
	}
}

void V2::World::copyAmericanRepublic() const
{
	// The government with elections on fixed dates, and all files that have to know of it. Made by tools/make_american_republic.py.
	namespace fs = std::filesystem;
	fs::copy((theConfiguration.isGfmEnabled() ? theConfiguration.getHybridFolder() : fs::path("configurables")) / "american_republic",
		 "output" / theConfiguration.getOutputName(),
		 fs::copy_options::overwrite_existing | fs::copy_options::recursive);
}

void V2::World::copyGfmFiles() const
{
	/* The output is a complete copy of GFM with history, countries, cultures and religions replaced by ours. Files we have to change so they'd work
	 * with those are in configurables/GFM/output (made by tools/make_gfm.py out of an installed GFM), and get copied over everything else.
	 */
	Log(LogLevel::Info) << "<- Copying GFM files";
	namespace fs = std::filesystem;
	constexpr auto overwrite = fs::copy_options::overwrite_existing | fs::copy_options::recursive;
	const auto& gfm = theConfiguration.getVic2Path();
	const auto& out = "output" / theConfiguration.getOutputName();

	// map
	fs::copy(gfm / "map", out / "map", overwrite);
	std::ifstream gfmDefaultMap(gfm / "map/default.map");
	std::ofstream defaultMap(out / "map/default.map");
	if (!gfmDefaultMap.is_open() || !defaultMap.is_open())
		throw std::runtime_error("Could not create default.map!");
	std::string line;
	while (std::getline(gfmDefaultMap, line))
	{
		if (line.starts_with("definitions"))
			line = "definitions = \"../mod/" + theConfiguration.getOutputName().string() + "/map/definition.csv\"";
		defaultMap << line << "\n";
	}
	defaultMap.close();

	// Our events and decisions are made for the vanilla map and rules, except for those generated for this very save.
	for (const auto& [folder, dynamicFiles]: {std::pair("events", &events), std::pair("decisions", &decisions)})
	{
		for (const auto& file: commonItems::GetAllFilesInFolder(out / folder))
			if (!dynamicFiles->contains(file.string()))
				fs::remove(out / folder / file);
	}
	fs::remove_all(out / "technologies");

	for (const auto* folder: {"battleplans", "decisions", "events", "interface", "inventions", "news", "poptypes", "technologies", "tutorial", "units"})
	{
		if (commonItems::DoesFolderExist(gfm / folder))
			fs::copy(gfm / folder, out / folder, overwrite);
	}

	// Vic2 uses the first translation it finds, going by file name. Ours start with 0_, and GFM has some of those as well.
	for (const auto& file: commonItems::GetAllFilesInFolder(gfm / "localisation"))
	{
		auto target = out / "localisation" / file;
		if (commonItems::DoesFileExist(target))
			target = out / "localisation" / ("0_z_GFM_" + file.string());
		fs::copy_file(gfm / "localisation" / file, target, fs::copy_options::overwrite_existing);
	}

	// gfx. Flags are already done.
	for (const auto& folder: commonItems::GetAllSubfolders(gfm / "gfx"))
	{
		if (folder == "flags")
			continue;
		fs::create_directories(out / "gfx" / folder);
		fs::copy(gfm / "gfx" / folder, out / "gfx" / folder, overwrite);
	}

	// common
	const std::set<std::string> ourFiles = {"bookmarks.txt", "countries.txt", "country_colors.txt", "cultures.txt", "defines.lua", "religion.txt"};
	for (const auto& file: commonItems::GetAllFilesInFolder(gfm / "common"))
	{
		if (!ourFiles.contains(file.string()))
			fs::copy_file(gfm / "common" / file, out / "common" / file, fs::copy_options::overwrite_existing);
	}

	fs::copy(theConfiguration.getHybridFolder() / "output", out, overwrite);
	copyAmericanRepublic();

	// Our names file precedes GFM's, and must not rename nations of GFM which use the same tag as some other nation of ours.
	std::set<std::string> gfmTags;
	std::ifstream gfmCountries(gfm / "common/countries.txt");
	while (std::getline(gfmCountries, line))
	{
		if (line.size() > 3 && line[0] != '#' && line.find("countries/") != std::string::npos)
			gfmTags.insert(line.substr(0, 3));
	}
	std::ifstream namesIn(out / "localisation/0_Names.csv");
	std::stringstream names;
	while (std::getline(namesIn, line))
	{
		if (line.size() > 3 && (line[3] == ';' || line[3] == '_') && gfmTags.contains(line.substr(0, 3)))
			continue;
		names << line << "\n";
	}
	namesIn.close();
	std::ofstream namesOut(out / "localisation/0_Names.csv");
	if (!namesOut.is_open())
		throw std::runtime_error("Could not update 0_Names.csv!");
	namesOut << names.str();
	namesOut.close();
	dropLeftoverGfmNames(out / "localisation");

	// Some of our events turn a nation into one that is only there if the save had it. Vic2 has no answer to a missing one, so those events go.
	for (const auto* file: {"converterEvents.txt", "nationalconverter.txt", "postColonial.txt"})
	{
		std::ifstream eventsIn(out / "events" / file);
		if (!eventsIn.is_open())
			continue;
		const std::regex changeTag(R"(\bchange_tag\s*=\s*([A-Z][A-Z0-9]{2})\b)");
		std::string kept;
		std::string event;
		auto missingTag = false;
		while (std::getline(eventsIn, line))
		{
			event += line + "\n";
			if (std::smatch match; std::regex_search(line, match, changeTag) && !countries.contains(match[1].str()))
				missingTag = true;
			if (!line.starts_with("}")) // the end of an event is the only bracket without indentation
				continue;
			if (!missingTag)
				kept += event;
			event.clear();
			missingTag = false;
		}
		eventsIn.close();
		std::ofstream eventsOut(out / "events" / file);
		eventsOut << kept << event;
	}
	// No hybridization.txt here: Vic2ToHoI4 takes its presence for an HPM map.
}

// Vic2 keeps the first text it finds for a key, going through the files by name. GFM's 000_*.csv come before our 0_*.csv
// and still name nations which GFM no longer has: our Salish would be called Salzburg.
void V2::World::dropLeftoverGfmNames(const std::filesystem::path& localisationPath)
{
	const auto readTexts = [](const std::filesystem::path& file) {
		std::map<std::string, std::string> texts;
		std::ifstream in(file);
		std::string line;
		while (std::getline(in, line))
		{
			const auto keyEnd = line.find(';');
			if (keyEnd == std::string::npos || keyEnd == 0 || line[0] == '#')
				continue;
			texts.emplace(line.substr(0, keyEnd), line.substr(keyEnd + 1, line.find(';', keyEnd + 1) - keyEnd - 1));
		}
		return texts;
	};
	const std::set<std::string> ourFiles = {"0_Names.csv", "0_ProvinceNames.csv"};
	std::map<std::string, std::string> ourTexts;
	for (const auto& file: ourFiles)
		ourTexts.merge(readTexts(localisationPath / file));
	ourTexts.erase("KEY"); // the header

	std::vector<std::filesystem::path> otherFiles;
	std::set<std::string> reusedTags; // the names of governments go as well when the tag was another nation
	for (const auto& file: commonItems::GetAllFilesInFolder(localisationPath))
	{
		if (ourFiles.contains(file.string()))
			continue;
		otherFiles.push_back(file);
		if (file.string().starts_with("0_z_GFM_"))
			continue;
		for (const auto& [key, text]: readTexts(localisationPath / file))
		{
			if (const auto ours = ourTexts.find(key); key.size() == 3 && ours != ourTexts.end() && ours->second != text)
				reusedTags.insert(key);
		}
	}

	std::set<std::string> governments;
	std::ifstream governmentsFile(localisationPath.parent_path() / "common/governments.txt");
	std::string line;
	while (std::getline(governmentsFile, line))
	{
		if (const auto nameEnd = line.find_first_of(" =\t"); nameEnd != std::string::npos && nameEnd > 0 && line.find('{') != std::string::npos)
			governments.insert(line.substr(0, nameEnd));
	}

	for (const auto& file: otherFiles)
	{
		std::ifstream in(localisationPath / file, std::ios::binary);
		std::string kept;
		bool dropped = false;
		while (std::getline(in, line))
		{
			const auto key = line.substr(0, line.find(';'));
			if (ourTexts.contains(key) ||
				 (key.size() > 4 && key[3] == '_' && reusedTags.contains(key.substr(0, 3)) && governments.contains(key.substr(4))))
			{
				dropped = true;
				continue;
			}
			kept += line;
			if (!in.eof())
				kept += '\n';
		}
		in.close();
		if (dropped)
			std::ofstream(localisationPath / file, std::ios::binary) << kept;
	}
}

void V2::World::copyHpmFiles() const
{
	Log(LogLevel::Info) << "<- Copying HPM files";
	const auto& hpm = theConfiguration.getVic2Path();
	const auto& out = "output" / theConfiguration.getOutputName();

	std::filesystem::copy(hpm / "map", out / "map", std::filesystem::copy_options::overwrite_existing | std::filesystem::copy_options::recursive);
	std::filesystem::copy_file("configurables/HPM/map/default.map", out / "map/default.map", std::filesystem::copy_options::overwrite_existing);
	std::ofstream defaultMap(out / "map/default.map", std::ios_base::app);
	defaultMap << "\ndefinitions = \"../mod/" << theConfiguration.getOutputName().string() << "/map/definition.csv\"\n";
	defaultMap.close();

	// gfx/interface
	std::filesystem::copy(hpm / "gfx/interface/leaders", out / "gfx/interface/leaders", std::filesystem::copy_options::overwrite_existing);
	const auto& gfxInterfaceFiles = commonItems::GetAllFilesInFolder(hpm / "gfx/interface");
	for (const auto& file: gfxInterfaceFiles)
	{
		if (file.filename().string() == "icon_religion.dds")
			continue;
		std::filesystem::copy_file(hpm / "gfx/interface" / file, out / "gfx/interface" / file, std::filesystem::copy_options::overwrite_existing);
	}

	// gfx/anims
	std::filesystem::copy(hpm / "gfx/anims", out / "gfx/anims", std::filesystem::copy_options::overwrite_existing);

	// interface
	const auto& interfaceFiles = commonItems::GetAllFilesInFolder(hpm / "interface");
	for (const auto& file: interfaceFiles)
	{
		if (file.filename().string() == "general_gfx.gfx")
			continue;
		std::filesystem::copy_file(hpm / "interface" / file, out / "interface" / file, std::filesystem::copy_options::overwrite_existing);
	}

	std::filesystem::copy(hpm / "localisation", out / "localisation", std::filesystem::copy_options::overwrite_existing);

	// technologies & inventions
	std::filesystem::remove_all(out / "technologies");
	std::filesystem::copy("configurables/HPM/technologies", out / "technologies");
	std::filesystem::copy(hpm / "inventions", out / "inventions", std::filesystem::copy_options::overwrite_existing);
	std::filesystem::copy(hpm / "gfx/pictures/tech", out / "gfx/pictures/tech", std::filesystem::copy_options::overwrite_existing);

	// events & decisions
	for (const auto& file: commonItems::GetAllFilesInFolder(hpm / "events"))
	{
		std::filesystem::remove(out / "events" / file);
		std::filesystem::copy_file(hpm / "events" / file, out / "events" / file);
	}
	for (const auto& file: commonItems::GetAllFilesInFolder("configurables/HPM/events"))
	{
		std::filesystem::remove(out / "events" / file);
		std::filesystem::copy_file("configurables/HPM/events" / file, out / "events" / file);
	}
	for (const auto& file: commonItems::GetAllFilesInFolder(hpm / "decisions"))
	{
		std::filesystem::remove(out / "decisions" / file);
		std::filesystem::copy_file(hpm / "decisions" / file, out / "decisions" / file);
	}
	for (const auto& file: commonItems::GetAllFilesInFolder("configurables/HPM/decisions"))
	{
		std::filesystem::remove(out / "decisions" / file);
		std::filesystem::copy_file("configurables/HPM/decisions" / file, out / "decisions" / file);
	}

	// common
	for (const auto& file: commonItems::GetAllFilesInFolder(hpm / "common"))
	{
		if (file == "cb_types.txt" || file == "rebel_types.txt")
			std::filesystem::remove(out / "common" / file);
		else if (commonItems::DoesFileExist(out / "common" / file))
			continue;
		std::filesystem::copy_file(hpm / "common" / file, out / "common" / file);
	}
	for (const auto& file: commonItems::GetAllFilesInFolder("configurables/HPM/common/countries"))
	{
		std::filesystem::remove(out / "common/countries" / file);
		std::filesystem::copy_file("configurables/HPM/common/countries" / file, out / "common/countries" / file);
	}

	std::filesystem::copy(hpm / "battleplans", out / "battleplans", std::filesystem::copy_options::overwrite_existing);
	std::filesystem::copy(hpm / "poptypes", out / "poptypes", std::filesystem::copy_options::overwrite_existing);
	std::filesystem::copy(hpm / "units", out / "units", std::filesystem::copy_options::overwrite_existing);

	// news
	const auto& newsFiles = commonItems::GetAllFilesInFolder(hpm / "news");
	for (const auto& file: newsFiles)
	{
		if (commonItems::DoesFileExist(out / "news" / file))
			continue;
		std::filesystem::copy_file(hpm / "news" / file, out / "news" / file);
	}

	// flags
	for (const auto& file: commonItems::GetAllFilesInFolder("configurables/HPM/gfx/flags"))
	{
		std::filesystem::remove(out / "gfx/flags" / file);
		std::filesystem::copy_file("configurables/HPM/gfx/flags" / file, out / "gfx/flags" / file);
	}

	// localisation
	for (const auto& file: commonItems::GetAllFilesInFolder("configurables/HPM/localisation"))
	{
		std::filesystem::remove(out / "localisation" / file);
		std::filesystem::copy_file("configurables/HPM/localisation" / file, out / "localisation" / file);
	}

	// flag for vic2tohoi4
	std::ofstream flagFile(out / "hybridization.txt");
	if (!flagFile.is_open())
	{
		throw std::runtime_error("Could not write hybridization file to output/" + theConfiguration.getOutputName().string() + "/hybridization.txt - " +
										 commonItems::GetLastErrorString());
	}
	flagFile << "HPM";
	flagFile.close();
}

void V2::World::updateCountryDetails()
{
	for (const auto& [tag, country]: countries)
	{
		for (const auto& party: country->getParties()) // load parties from countryDetails
		{
			if (!party.getPolicies().contains("social_policy"))
			{
				if (const auto& partyType = partyTypeMapper.getPartyTypeByIdeology(party.getIdeology()); partyType)
				{
					const auto& defaultPosition = partyType->getPolicyPosition("social_policy");
					country->addPolicy(party.getName(), "social_policy", defaultPosition);
				}
			}
		}
	}
}

void V2::World::processShatteredHre(const std::optional<std::string>& eu4HreTag)
{
	if (!eu4HreTag)
		return;

	const auto& v2HreTag = countryMapper.getV2Tag(*eu4HreTag);
	if (!v2HreTag)
		return;

	decisions["shattered_hre.txt"] = customizeFile("blankMod/output/decisions/shattered_hre.txt", std::regex("\\bHLR\\b"), *v2HreTag);
	events["shattered_hre.txt"] = customizeFile("blankMod/output/events/shattered_hre.txt", std::regex("\\bHLR\\b"), *v2HreTag);

	const auto& tagAdj = getCountry(*v2HreTag)->getLocalisation().getLocalAdjective();
	localisations["0_shattered_hre.csv"] = customizeFile("blankMod/output/localisation/0_shattered_hre.csv", std::regex("\\bHoly Roman\\b"), tagAdj);
}

std::string V2::World::customizeFile(const std::string& filePath, const std::regex& oldRegex, const std::string& newString)
{
	std::ifstream input(filePath);
	if (!input.is_open())
		throw std::runtime_error("Could not open " + filePath + " for reading!");
	std::stringstream inStream;
	inStream << input.rdbuf();
	auto fileString = inStream.str();
	input.close();
	return std::regex_replace(fileString, oldRegex, newString);
}

void V2::World::outputDynamicContent() const
{
	for (const auto& [file, decision]: decisions)
	{
		std::ofstream out("output" / theConfiguration.getOutputName() / "decisions" / file);
		if (!out.is_open())
			throw std::runtime_error("Could not open " + file + " for writing!");
		out << decision;
	}

	for (const auto& [file, event]: events)
	{
		std::ofstream out("output" / theConfiguration.getOutputName() / "events" / file);
		if (!out.is_open())
			throw std::runtime_error("Could not open " + file + " for writing!");
		out << event;
	}

	for (const auto& [file, localisation]: localisations)
	{
		std::ofstream out("output" / theConfiguration.getOutputName() / "localisation" / file);
		if (!out.is_open())
			Log(LogLevel::Debug) << "Could not open " + file + " for writing!";
		out << localisation;
	}
}

void V2::World::addSetupDecisions()
{
	for (const auto& [unused, country]: countries)
	{
		if (!country->getProvinces().empty())
		{
			country->addDecision("syrian_question");
			break;
		}
	}
}