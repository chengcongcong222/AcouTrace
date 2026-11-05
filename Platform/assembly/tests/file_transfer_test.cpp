#include "internal/file_transfer.hpp"
#include <cassert>

int main() {
  using namespace ns3_factory::assembly::internal;
  std::array<std::byte,32> identity{};
  for(std::size_t i=0;i<identity.size();++i)identity[i]=static_cast<std::byte>(i);
  std::vector<std::byte> source(33);
  for(std::size_t i=0;i<source.size();++i)source[i]=static_cast<std::byte>(i+1);
  auto frames=BuildFileFrames(source,16,identity);
  assert(frames && frames->size()==3);
  for(std::size_t i=0;i<3;++i) {
    const auto& f=(*frames)[i];
    assert(f.size()==72 && f[0]==std::byte{'C'} && f[3]==std::byte{'1'});
    assert(f[4]==static_cast<std::byte>(i) && f[8]==std::byte{3});
    assert(f[12]==static_cast<std::byte>(i==2?1:16));
    assert(f[16]==std::byte{33});
    assert(std::equal(identity.begin(),identity.end(),f.begin()+24));
  }
  assert((*frames)[2][56]==std::byte{33} && (*frames)[2][57]==std::byte{0});
  assert(!BuildFileFrames({},16,identity));
  assert(!BuildFileFrames(source,0,identity));
  assert(!BuildFileFrames(source,2049,identity));
  std::vector<std::byte> limit(65536);
  assert(BuildFileFrames(limit,128,identity)->size()==512);
  assert(!BuildFileFrames(limit,16,identity));
  limit.push_back(std::byte{0});
  assert(!BuildFileFrames(limit,2048,identity));
}
