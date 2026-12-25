#include "FlagUtils.h"
#include "Log.h"
#include "targa.h"
#include <algorithm>
#include <vector>

bool V2::createColonialFlag(const std::filesystem::path& colonialOverlordPath,
	 const std::filesystem::path& colonialBasePath,
	 const std::filesystem::path& targetPath)
{
	tga_image ColonialBase;
	tga_image Corner;

	tga_result res = tga_read(&ColonialBase, colonialBasePath.string().c_str());
	if (0 != res)
	{
		Log(LogLevel::Error) << "Failed to create colonial flag: could not open " << colonialBasePath.string();
		Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
		return false;
	}

	res = tga_read(&Corner, colonialOverlordPath.string().c_str());
	if (0 != res)
	{
		Log(LogLevel::Error) << "Failed to create colonial flag: could not open " << colonialOverlordPath.string();
		Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
		return false;
	}

	for (auto y = 0; y < 31; y++)
	{
		for (auto x = 0; x < 45; x++)
		{
			auto* targetAddress = tga_find_pixel(&ColonialBase, x, y);

			uint8_t* sample[4];
			sample[0] = tga_find_pixel(&Corner, 2 * x, 2 * y);
			sample[1] = tga_find_pixel(&Corner, 2 * x + 1, 2 * y);
			sample[2] = tga_find_pixel(&Corner, 2 * x, 2 * y + 1);
			sample[3] = tga_find_pixel(&Corner, 2 * x + 1, 2 * y + 1);

			uint8_t b = 0, g = 0, r = 0;
			auto tb = 0, tg = 0, tr = 0;

			for (auto px = 0; px < 4; px++)
			{
				res = tga_unpack_pixel(sample[px], Corner.pixel_depth, &b, &g, &r, nullptr);
				if (res)
				{
					Log(LogLevel::Error) << "Failed to create colonial flag: could not read pixel data";
					Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
					return false;
				}
				tb += b / 4;
				tg += g / 4;
				tr += r / 4;
			}

			res = tga_pack_pixel(targetAddress, ColonialBase.pixel_depth, tb, tg, tr, 255);
			if (res)
			{
				Log(LogLevel::Error) << "Failed to create colonial flag: could not write pixel data";
				Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
				return false;
			}
		}
	}
	res = tga_write(targetPath.string().c_str(), &ColonialBase);
	if (0 != res)
	{
		Log(LogLevel::Error) << "Failed to create colonial flag: could not write to " << targetPath.string();
		Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
		return false;
	}

	return true;
}

bool V2::createCustomFlag(const commonItems::Color& c1,
	 const commonItems::Color& c2,
	 const commonItems::Color& c3,
	 const std::filesystem::path& emblemPath,
	 const std::filesystem::path& basePath,
	 const std::filesystem::path& targetPath)
{
	tga_image base;
	tga_image emblem;

	auto res = tga_read(&base, basePath.string().c_str());
	if (res)
	{
		Log(LogLevel::Error) << "Failed to create custom flag: could not open " << basePath.string();
		Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
		return false;
	}

	res = tga_read(&emblem, emblemPath.string().c_str());
	if (res)
	{
		Log(LogLevel::Error) << "Failed to create custom flag: could not open " << emblemPath.string();
		Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
		return false;
	}

	for (auto y = 0; y < base.height; y++)
	{
		for (auto x = 0; x < base.width; x++)
		{
			auto* targetAddress = tga_find_pixel(&base, x, y);

			uint8_t r = 0, g = 0, b = 0;

			res = tga_unpack_pixel(targetAddress, base.pixel_depth, &b, &g, &r, nullptr);
			if (res)
			{
				Log(LogLevel::Error) << "Failed to create custom flag: could not read pixel data";
				Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
				return false;
			}

			const uint8_t c = ~r;
			const uint8_t m = ~g;
			const uint8_t z = ~b;

			auto tr = int(m * c1.r()) + int(c * c2.r()) + int(z * c3.r());
			auto tg = int(m * c1.g()) + int(c * c2.g()) + int(z * c3.g());
			auto tb = int(m * c1.b()) + int(c * c2.b()) + int(z * c3.b());

			tr /= 255;
			tg /= 255;
			tb /= 255;

			uint8_t oRed = 0, oGreen = 0, oBlue = 0, oAlpha = 0;

			auto* targetOverlayAddress = tga_find_pixel(&emblem, x, y);
			if (targetOverlayAddress)
			{
				res = tga_unpack_pixel(targetOverlayAddress, emblem.pixel_depth, &oBlue, &oGreen, &oRed, &oAlpha);
				if (res)
				{
					Log(LogLevel::Error) << "Failed to create custom flag: could not read pixel data";
					Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
					return false;
				}

				tr = oRed * oAlpha / 255 + tr * (255 - oAlpha) / 255;
				tg = oGreen * oAlpha / 255 + tg * (255 - oAlpha) / 255;
				tb = oBlue * oAlpha / 255 + tb * (255 - oAlpha) / 255;
			}
			else
			{
				Log(LogLevel::Warning) << "No targetOverlayAddress, error with targa handling.";
			}

			res = tga_pack_pixel(targetAddress, base.pixel_depth, tb, tg, tr, 255);
			if (res)
			{
				Log(LogLevel::Error) << "Failed to create custom flag: could not write pixel data";
				Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
				return false;
			}
		}
	}

	res = tga_write(targetPath.string().c_str(), &base);
	if (res)
	{
		Log(LogLevel::Error) << "Failed to create custom flag: could not write to " << targetPath.string();
		Log(LogLevel::Error) << "Error message from targa: " << tga_error(res);
		return false;
	}

	return true;
}

bool V2::createResizedFlag(const std::filesystem::path& sourcePath, const std::filesystem::path& targetPath)
{
	constexpr int width = 93;
	constexpr int height = 64;

	tga_image source;
	auto res = tga_read(&source, sourcePath.string().c_str());
	if (!res && tga_is_colormapped(&source))
		res = tga_color_unmap(&source);
	if (res)
	{
		Log(LogLevel::Warning) << "Could not read flag " << sourcePath.string() << ": " << tga_error(res);
		return false;
	}

	std::vector<uint8_t> pixels(static_cast<size_t>(width) * height * 3);
	for (auto y = 0; y < height; ++y)
	{
		const auto top = y * source.height / height;
		const auto bottom = std::max(top + 1, (y + 1) * source.height / height);
		for (auto x = 0; x < width; ++x)
		{
			// average of everything that falls into this pixel
			const auto left = x * source.width / width;
			const auto right = std::max(left + 1, (x + 1) * source.width / width);
			auto tb = 0, tg = 0, tr = 0, count = 0;
			for (auto sy = top; sy < bottom; ++sy)
				for (auto sx = left; sx < right; ++sx)
				{
					uint8_t b = 0, g = 0, r = 0;
					res = tga_unpack_pixel(tga_find_pixel(&source, sx, sy), source.pixel_depth, &b, &g, &r, nullptr);
					if (res)
					{
						Log(LogLevel::Warning) << "Could not read pixels of flag " << sourcePath.string() << ": " << tga_error(res);
						tga_free_buffers(&source);
						return false;
					}
					tb += b;
					tg += g;
					tr += r;
					++count;
				}
			// Targa is stored bottom row first
			auto* target = &pixels[(static_cast<size_t>(height - 1 - y) * width + x) * 3];
			target[0] = static_cast<uint8_t>(tb / count);
			target[1] = static_cast<uint8_t>(tg / count);
			target[2] = static_cast<uint8_t>(tr / count);
		}
	}
	tga_free_buffers(&source);

	res = tga_write_bgr(targetPath.string().c_str(), pixels.data(), width, height, 24);
	if (res)
	{
		Log(LogLevel::Warning) << "Could not write flag " << targetPath.string() << ": " << tga_error(res);
		return false;
	}
	return true;
}
