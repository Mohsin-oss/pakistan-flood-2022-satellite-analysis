// JBASE-01 R01: recorded-threshold reproduction; not historical Otsu recovery.
var PROJECT_LABEL = 'REPLACE_WITH_SELECTED_PROJECT_ID';
if (PROJECT_LABEL === 'REPLACE_WITH_SELECTED_PROJECT_ID') {
  throw new Error('Enter the selected Earth Engine project ID in PROJECT_LABEL.');
}
var RUN = 'JBASE01_R01';
var folder = 'Pakistan_Flood_Journal_J1';
var generatedUTC = new Date().toISOString();
var aoi = ee.Geometry.Rectangle([67.20,26.40,68.60,28.10], null, false);
var crs = 'EPSG:32642', grid = [20,0,0,0,-20,0];
var bd = ['2022-05-06','2022-05-11','2022-05-18','2022-05-26',
          '2022-06-07','2022-06-17','2022-06-27'];
var ed = ['2022-08-29','2022-08-31'];
var s2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED').filterBounds(aoi);
var cs = ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED').filterBounds(aoi);
function onGrid(im) { return im.reproject({crs:crs, crsTransform:grid}); }
function scenes(date) {
  var d = ee.Date(date);
  return s2.filterDate(d,d.advance(1,'day'))
    .linkCollection(cs.filterDate(d,d.advance(1,'day')),['cs_cdf']);
}
function index(im) {
  var g=im.select('B3').toFloat(), s=im.select('B11').toFloat();
  return onGrid(g.subtract(s).divide(g.add(s)).rename('mndwi')
    .updateMask(g.add(s).neq(0)).updateMask(im.select('cs_cdf').gte(0.60))
    .updateMask(im.select('B8A').mask()).updateMask(im.select('B9').mask()));
}
function daily(date) {
  var empty=ee.Image.constant(0).float().rename('mndwi').selfMask();
  return onGrid(scenes(date).map(index).merge(ee.ImageCollection([empty])).median());
}
function period(dates) {
  var days=ee.ImageCollection.fromImages(dates.map(daily));
  return {median:onGrid(days.median()).clip(aoi),
          days:onGrid(days.count()).unmask(0,false).clip(aoi)};
}
function valid(im) {return im.mask().unmask(0,false).gt(0).clip(aoi);}
var b=period(bd), e=period(ed);
var bv=valid(b.median), ev=valid(e.median), domain=bv.and(ev);
var delta=e.median.subtract(b.median);
var raw=onGrid(e.median.gte(0.10994999254541872)
  .and(delta.gte(0.4200440926570086))).updateMask(domain);
var slope=onGrid(ee.Terrain.slope(ee.Image('USGS/SRTMGL1_003')));
var candidate=onGrid(raw.and(slope.lte(5)).selfMask());
var finalMask=candidate.connectedPixelCount(25,true).gte(25)
  .unmask(0,false).updateMask(domain).rename('flood');
var post=candidate.unmask(0,false).updateMask(domain);
// Keep flood+valid first, matching archived Stage6 band order.
var masks=finalMask.addBands(domain.rename('valid_observation'))
  .addBands(raw.rename('raw_candidate'))
  .addBands(post.rename('post_slope'))
  .addBands(bv.rename('baseline_valid')).addBands(ev.rename('event_valid'))
  .addBands(valid(slope).rename('slope_valid'))
  .toByte().unmask(255,false);
// Counts mean valid selected DATES, not number of scenes.
var diagnostics=b.median.rename('baseline_mndwi')
  .addBands(e.median.rename('event_mndwi'))
  .addBands(delta.rename('delta_mndwi'))
  .addBands(slope.rename('slope_degrees'))
  .addBands(b.days.rename('baseline_valid_dates'))
  .addBands(e.days.rename('event_valid_dates'))
  .addBands(daily(ed[0]).clip(aoi).rename('mndwi_20220829'))
  .addBands(daily(ed[1]).clip(aoi).rename('mndwi_20220831'))
  .toFloat().unmask(-9999,false);
function exportRaster(im,suffix,nodata) {
  Export.image.toDrive({image:im,description:RUN+'_'+suffix,folder:folder,
    fileNamePrefix:RUN+'_'+suffix,region:aoi,crs:crs,crsTransform:grid,
    maxPixels:1e9,fileFormat:'GeoTIFF',
    formatOptions:{cloudOptimized:true,noData:nodata}});
}
exportRaster(masks,'masks',255);
exportRaster(diagnostics,'diagnostics',-9999);
var inventory=ee.FeatureCollection([]);
bd.concat(ed).forEach(function(date) {
  var d=ee.Date(date), src=s2.filterDate(d,d.advance(1,'day'));
  var cloud=cs.filterDate(d,d.advance(1,'day'));
  print(date, 'S2 scenes',src.size(),'Cloud Score+ images',cloud.size());
  var rows=src.toList(src.size()).map(function(obj) {
    var im=ee.Image(obj), id=im.get('system:index');
    var matches=cloud.filter(ee.Filter.eq('system:index',id));
    return ee.Feature(null,{run:RUN,date:date,scene_index:id,
      s2_asset:ee.String('COPERNICUS/S2_SR_HARMONIZED/').cat(ee.String(id)),
      acquisition_utc:ee.Date(im.get('system:time_start')).format("YYYY-MM-dd'T'HH:mm:ss"),
      cloud_matches:matches.size(),cloud_indices:matches.aggregate_array('system:index')});
  });
  inventory=inventory.merge(ee.FeatureCollection(rows));
});
print('Unmatched scenes',inventory.filter(ee.Filter.neq('cloud_matches',1)));
Export.table.toDrive({collection:inventory,description:RUN+'_scenes',folder:folder,
  fileNamePrefix:RUN+'_scenes',fileFormat:'CSV'});
var config=ee.Feature(null,{run:RUN,project:PROJECT_LABEL,generated_utc:generatedUTC,
  baseline_dates:bd,event_dates:ed,aoi:[67.20,26.40,68.60,28.10],
  crs:crs,transform:grid,cloud_cutoff:0.60,event_threshold:0.10994999254541872,
  change_threshold:0.4200440926570086,slope_max_degrees:5,patch_min_cells:25,
  connectivity:8,threshold_origin:'historical_recorded_not_rederived',
  compositing:'scene_index_daily_median_then_period_median',
  baseline_water_exclusion:false,resampling:'default_nearest_no_explicit_resample',
  observation_count_unit:'valid_selected_dates',script_revision:'JBASE01_R01_v1'});
print('Configuration',config);
Export.table.toDrive({collection:ee.FeatureCollection([config]),description:RUN+'_config',
  folder:folder,fileNamePrefix:RUN+'_config',fileFormat:'CSV'});