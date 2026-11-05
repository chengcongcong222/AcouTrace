#pragma once
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>
#include <ns3_factory/contracts/errors.hpp>

namespace ns3_factory::assembly::internal {
inline constexpr std::size_t kFileHeaderBytes = 56;
inline auto BuildFileFrames(std::span<const std::byte> bytes, std::size_t chunk,
                            const std::array<std::byte,32>& identity)
    -> contracts::Result<std::vector<std::vector<std::byte>>> {
  if(bytes.empty() || bytes.size()>65536 || chunk<16 || chunk>2048)
    return std::unexpected(contracts::Error{contracts::ErrorCode::kInvalidArgument,
        "File transfer requires 1..65536 bytes and 16..2048 byte chunks"});
  const auto count=(bytes.size()+chunk-1)/chunk;
  if(count>512) return std::unexpected(contracts::Error{contracts::ErrorCode::kOutOfRange,
      "File transfer exceeds 512 frame service budget"});
  std::vector<std::vector<std::byte>> result;
  for(std::size_t i=0;i<count;++i) {
    auto& frame=result.emplace_back(kFileHeaderBytes+chunk,std::byte{0});
    frame[0]=std::byte{'C'};frame[1]=std::byte{'F'};
    frame[2]=std::byte{'T'};frame[3]=std::byte{'1'};
    const auto put=[&](std::size_t at,std::uint64_t v,std::size_t n) {
      for(std::size_t j=0;j<n;++j) frame[at+j]=static_cast<std::byte>((v>>(8*j))&255);
    };
    const auto size=std::min(chunk,bytes.size()-i*chunk);
    put(4,i,4);put(8,count,4);put(12,size,4);put(16,bytes.size(),8);
    std::copy(identity.begin(),identity.end(),frame.begin()+24);
    std::copy_n(bytes.begin()+i*chunk,size,frame.begin()+kFileHeaderBytes);
  }
  return result;
}
}  // namespace ns3_factory::assembly::internal
