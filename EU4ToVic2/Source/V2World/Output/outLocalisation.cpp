#include "output.h"

void V2::Localisation::outputNames(std::ostream& output) const
{
	output << Localisation::convert(tag);
	for (int i = 0; i < V2::Localisation::numLanguages; ++i)
	{
		output << ';' << Localisation::convert(name[i], i);
	}
	output << "x\n";

	output << Localisation::convert(tag) << "_ADJ";
	for (int i = 0; i < V2::Localisation::numLanguages; ++i)
	{
		output << ';' << Localisation::convert(adjective[i], i);
	}
	output << "x\n";
}

std::ostream& V2::operator<<(std::ostream& output, const Localisation& localisation)
{
	localisation.outputNames(output);

	for (const auto& party: localisation.parties)
	{
		output << Localisation::convert(party.key);
		for (int i = 0; i < V2::Localisation::numLanguages; ++i)
		{
			output << ';' << Localisation::convert(party.name[i], i);
		}
		output << "x\n";
	}

	return output;
}
