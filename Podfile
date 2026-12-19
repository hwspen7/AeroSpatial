platform :ios, '17.0'
project 'AeroSpatial.xcodeproj'

# Opt-in only: simulation builds work without DJI CocoaPods.
# CocoaPods pulls the binary SDK, which is not redistributed in this repository.
target 'AeroSpatial' do
  if ENV['AEROSPATIAL_DJI_PODSPEC']
    pod 'DJI-SDK-iOS', :podspec => ENV.fetch('AEROSPATIAL_DJI_PODSPEC')
  else
    pod 'DJI-SDK-iOS', '4.16.2'
  end
end
