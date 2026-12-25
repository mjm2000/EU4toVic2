#include "Country/EU4Country.h"
#include "GameVersion.h"
#include "Mappers/IdeaEffects/IdeaEffectMapper.h"
#include "gtest/gtest.h"

namespace
{
EU4::Country makeCountry(const std::string& body)
{
	std::stringstream ideas;
	const mappers::IdeaEffectMapper ideaEffectMapper(ideas);
	std::stringstream input(body);
	return EU4::Country("C01", GameVersion("1.37"), input, ideaEffectMapper);
}
} // namespace

TEST(EU4World_Country_EU4CountryNameTests, accentsAreKept)
{
	const auto country = makeCountry("= { name=\"S\xe3o Paulo\" }");

	ASSERT_EQ("S\xc3\xa3o Paulo", country.getName());
}

TEST(EU4World_Country_EU4CountryNameTests, rawColonialKeysAreCleaned)
{
	ASSERT_EQ("Tasmania", makeCountry("= { name=\"COLONIAL_TASMANIA_Tasmania\" }").getName());
	ASSERT_EQ("Van Diemens Land", makeCountry("= { name=\"COLONIAL_TASMANIA_Van_Diemens_Land\" }").getName());
	ASSERT_EQ("New South Wales", makeCountry("= { name=\"COLONIAL_NEW_SOUTH_WALES_Root_Culture_GetName_New_South_Wales\" }").getName());
}

TEST(EU4World_Country_EU4CountryNameTests, ordinaryNamesAreUntouched)
{
	ASSERT_EQ("New Jersey", makeCountry("= { name=\"New Jersey\" }").getName());
}
