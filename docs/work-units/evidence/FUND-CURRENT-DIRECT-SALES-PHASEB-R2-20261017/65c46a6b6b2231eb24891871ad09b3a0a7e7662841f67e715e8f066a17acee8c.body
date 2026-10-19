function ThfundFundList() {
    this.fundGroupInfo = [];
    this.fundListData = {};
    this.currentFundListData = [];
    this.sortField = '';
    this.sortord = '';
    this.sortIconBaseSrc = '/sites/all/themes/thfund/images/';
    this.sortIconSrc = this.sortIconBaseSrc + 'thfund-fund-list-sort@2x.png';
    this.sortUpIconSrc = this.sortIconBaseSrc + 'thfund-fund-list-sort-up@2x.png';
    this.sortDownIconSrc = this.sortIconBaseSrc + 'thfund-fund-list-sort-down@2x.png';
    this.wrapperWidth = 1240;
    this.nullShowText = '--';
    this.nullShowTextClass = 'thfund-fund-list-null-show-text';
    this.nullShowTextSortNum = '-999999';
    this.fundBuyDomain = 'https://etrade.thfund.com.cn';
    this.allFundBtn = true;
    this.searchBtn = true;
    this.tbodyTableHeight = 282;
    this.tableColWidth = {
      fundName:'160px',
      fundCode:'104px',
      netValue:'96px',
      totalNetValue:'90px',
      dayInc:'76px',
      yearInc:'110px',
      setupInc:'96px',
      incomeRatio:'144px',
      incomeUnit:'90px',
      transactionDate:'112px',
      handle:'120px',
    };
    this.showCount = 6;
    this.fixedFundTypePosition = false;
    this.fixedFundTypePositionMarginBottom = '-10px';
    this.incomeUnitTipsPositionDownCriticalIndex = 0; //万份收益提示浮窗位置偏下的临界index，从0开始，比如0，那么index小于等于0的浮窗位置在下面，index大于0的浮窗位置在上面
}

ThfundFundList.prototype.frontInit = function(element) {
  var t = this;
  t.searchBtn = false;
  element.append(t.getBaseHtml());
  t.element = element;
  t.fixedFundTypePosition = true;
  t.updateHtmlAfterHandle = 'incomeRatioAndincomeUnitShowStatus'

  t.getHotRecomFundApi(function(hotFundInfo){
    var hasHotFund = hotFundInfo.length ? true : false;
    t.getGroupConfApi(function(fundGroupInfo){
      t.frontGroupHtmlUpdate(fundGroupInfo, hasHotFund)
      // t.frontGroupHtmlUpdate(fundGroupInfo, false, true)
      t.thfundFundGroupInfo = fundGroupInfo
      t.fundListData.hot = hotFundInfo;
      if (hasHotFund) {
        t.listDataUpdate(hotFundInfo);
        // t.fixedTbodyTableHeight(element, 6);
      }else{
        //请求第一个分组
        if (fundGroupInfo.length) {
          t.getFundByGroupApi(fundGroupInfo['0'].fund_group_tid, 0, function(fundDatas){
            t.fundListData[fundGroupInfo[0].fund_group_tid] = {};
            t.fundListData[fundGroupInfo[0].fund_group_tid][0] = fundDatas;
            t.listDataUpdate(fundDatas);
            // t.fixedTbodyTableHeight(element, 6);
          })
        }
      }

      // //请求全部分组
      // if (fundGroupInfo.length) {
      //   t.getFundByGroupApi(0, 0, function(fundDatas){
      //     t.fundListData[0] = {};
      //     t.fundListData[0][0] = fundDatas;
      //     t.listDataUpdate(fundDatas);
      //     // t.fixedTbodyTableHeight(element, 12);
      //   })
      // }

      t.listenFundGroupClick();
      t.listenFundTypeClick();
      t.listenSortClick();
    });
  })
}

ThfundFundList.prototype.getFundByGroupApi = function(fund_group, fund_type, success) {
  jQuery.ajax({
    url:'/thfund/funds/api/'+fund_group+'/'+fund_type,
    type:'get',
    success:function(data){
      if (data.retCode == 0) {
        success(data.fundDataInfo)
      }
    }
  });
}

ThfundFundList.prototype.getHotRecomFundApi = function(success) {
  reqUrl = "/thfund/fundList/hotRecom/api/Mainpage";
  jQuery.ajax({
    url: reqUrl,
    type: "get",
    success: function (data) {
      if (data.retCode == 0) {
        success(data.fundListInfos)
      }
    }
  });
}

ThfundFundList.prototype.getNewFundTagHtml = function(data) {
  var newFundTagHtml = '';
  if (data) {
    newFundTagHtml += '<div class="thfund-new-fund-tag">新发</div>';
  }
  return newFundTagHtml;
}

ThfundFundList.prototype.getFundTagHtml = function(data) {
  var fundTagsHtml = '';
  if (data && data.length > 0) {
    for (var i = 0; i < data.length; i++) {
      fundTagsHtml += '<div class="thfund-fund-tag">' + data[i] + '</div>';
    }
  }
  return fundTagsHtml;
}

ThfundFundList.prototype.getIncomeUnitTipsHtml = function(data) {
  var incomeUnitTipsHtml = '';
  if (data.fundIsCurrency && data.incomeUnitTips) {
    incomeUnitTipsHtml += '<span class="incomeUnit-Tips-pop">'+data.incomeUnitTips+'<span class="incomeUnit-Tips-triangle"></span></span>';
  }
  return incomeUnitTipsHtml;
}

ThfundFundList.prototype.getFundBuyBtnGotoUrl = function(fund_code) {
  return this.fundBuyDomain + '/webtrade/page/fund/fundList.html?fundcode=' + fund_code;
}

ThfundFundList.prototype.getFundDingtouBtnGotoUrl = function(fund_code) {
  return this.fundBuyDomain + '/webtrade/page/saveplanNormal/index.html?fundcode=' + fund_code;
}

ThfundFundList.prototype.getFundBtnHtml = function(data) {
  var t = this;
  if (data.buy_status == 0 || !data.buy_status) {
    var buy = '<a href="javascript:void(0)" class="thfund-fund-list-buy disabled">购买</a>';
  } else {
    var buy = '<a class="thfund-fund-list-buy" href="' + t.getFundBuyBtnGotoUrl(data.fundCode) + '">购买</a>';
  }
  if (data.dingtou_status == 0 || !data.dingtou_status) {
    var dingtou = '<a class="thfund-fund-list-dingtou disabled" href="javascript:void(0)">定投</a>';
  } else {
    var dingtou = '<a class="thfund-fund-list-dingtou" href="' + t.getFundDingtouBtnGotoUrl(data.fundCode) + '">定投</a>';
  }

  if (data.fundIsNew) {
    //新发基金
    var buy = '<a href="' + t.getFundBuyBtnGotoUrl(data.fundCode) + '" class="thfund-fund-list-rengou">认购</a>';
    var dingtou = '';
  }else if (data.basicFundStatus === '0' || data.block_status === '1'){
    var buy =  '<a class="thfund-fund-list-buy disabled" href="javascript:void(0)">购买</a>';
    var dingtou = '<a class="thfund-fund-list-dingtou disabled" href="javascript:void(0)">定投</a>';
  }else{
    
  }

  return buy + dingtou;
}

ThfundFundList.prototype.getViewDetailsBtnHtml = function(data) {
  return '<a class="thfund-fund-list-view-details" href="/fundinfo/' + data.fundCode + '">查看详情</a>';
}

ThfundFundList.prototype.formatTransactionDate = function(date) {
  if (date != this.nullShowText) {
    return date.substring(0, 4)+'/'+date.substring(4, 6)+'/'+date.substring(6, 8);
  }
  return date;
}

ThfundFundList.prototype.fundDatasConvert = function(data) {
  var t = this;
  for(var i = 0; i < data.length; i++){
    if (data[i].tdd_id === null) {
      data[i].netValue = t.nullShowText;
      data[i].totalNetValue = t.nullShowText;
      data[i].dayInc = t.nullShowText;
      data[i].yearInc = t.nullShowText;
      data[i].setupInc = t.nullShowText;
      data[i].incomeRatio = t.nullShowText;
      data[i].incomeUnit = t.nullShowText;
      data[i].transactionDate = t.nullShowText;

      data[i].monthInc = t.nullShowText;
      data[i].seasonInc = t.nullShowText;
      data[i].halfInc = t.nullShowText;
      data[i]['3yearInc'] = t.nullShowText;
      data[i].thisYearInc = t.nullShowText;
      data[i].annualYeildFound = t.nullShowText;

      data[i].oneDayClass = t.nullShowTextClass;
      data[i].oneYearClass = t.nullShowTextClass;
      data[i].setupIncClass = t.nullShowTextClass;
      data[i].incomeRatioClass = t.nullShowTextClass;
      data[i].incomeUnitClass = t.nullShowTextClass;

      data[i].monthIncClass = t.nullShowTextClass;
      data[i].seasonIncClass = t.nullShowTextClass;
      data[i].halfIncClass = t.nullShowTextClass;
      data[i]['3yearIncClass'] = t.nullShowTextClass;

      data[i].thisYearIncClass = t.nullShowTextClass;
      data[i].annualYeildFoundClass = t.nullShowTextClass;
    }
  }
}

ThfundFundList.prototype.listDataUpdate = function(data) {
  var t = this;
  t.currentFundListData = data;
  var tbodyHtml = '';
  t.fundDatasConvert(data)
  for(var i = 0; i < data.length; i++){
    var newFundTagHtml = t.getNewFundTagHtml(data[i].fundIsNew);
    var fundTagsHtml = t.getFundTagHtml(data[i].fund_tag);
    // var fundBtnHtml = t.getFundBtnHtml(data[i]);
    var fundBtnHtml = t.getViewDetailsBtnHtml(data[i]);
    var incomeUnitTipsHtml = t.getIncomeUnitTipsHtml(data[i]);
    var incomeUnitTipsClass = ' incomeUnit-Tips';
    if (i <= t.incomeUnitTipsPositionDownCriticalIndex) {
      incomeUnitTipsClass += ' incomeUnit-Tips-Down';
    }
    if (!incomeUnitTipsHtml) {
      incomeUnitTipsClass = '';
    }
    if (t.tbodyTrCallback) {
      tbodyHtml += t[t.tbodyTrCallback](data[i], newFundTagHtml, fundTagsHtml, fundBtnHtml, incomeUnitTipsHtml, incomeUnitTipsClass);
      continue;
    }
    tbodyHtml += '<tr>\
                    <td style="width: '+t.tableColWidth.fundName+';" class="'+((newFundTagHtml || fundTagsHtml) ? 'thfund-fund-list-tag-td' : '')+'">\
                      <div class="thfund-fund-list-fund-name"><a href="/fundinfo/'+data[i].fundCode+'" title="'+data[i].fundName+'">'+data[i].fundName+'</a></div>\
                      <div class="thfund-fund-list-tag">'+newFundTagHtml+fundTagsHtml+'</div>\
                    </td>\
                    <td style="width: '+t.tableColWidth.fundCode+';" class="thfund-fund-list-fund-code"><a href="/fundinfo/'+data[i].fundCode+'">'+data[i].fundCode+'</a></td>\
                    <td style="width: '+t.tableColWidth.netValue+';">'+data[i].netValue+'</td>\
                    <td style="width: '+t.tableColWidth.totalNetValue+';">'+data[i].totalNetValue+'</td>\
                    <td style="width: '+t.tableColWidth.dayInc+';" class="'+data[i].oneDayClass+'">'+data[i].dayInc+'</td>\
                    <td style="width: '+t.tableColWidth.yearInc+';" class="'+data[i].oneYearClass+'">'+data[i].yearInc+'</td>\
                    <td style="width: '+t.tableColWidth.setupInc+';" class="'+data[i].setupIncClass+'">'+data[i].setupInc+'</td>\
                    <td style="width: '+t.tableColWidth.incomeRatio+';" class="'+data[i].incomeRatioClass+'">'+data[i].incomeRatio+'</td>\
                    <td style="width: '+t.tableColWidth.incomeUnit+';" class="'+data[i].incomeUnitClass+incomeUnitTipsClass+'">'+data[i].incomeUnit+incomeUnitTipsHtml+'</td>\
                    <td style="width: '+t.tableColWidth.transactionDate+';">'+t.formatTransactionDate(data[i].transactionDate)+'</td>\
                    <td style="width: '+t.tableColWidth.handle+';">\
                      '+fundBtnHtml+'\
                    </td>\
                  </tr>';
  }
  jQuery('.thfund-fund-list-tbody-table tbody').html(tbodyHtml);
  t.fixedTbodyTableHeight();

  if (t.updateHtmlAfterHandle) {
    t[t.updateHtmlAfterHandle](data)
  }

  t.nullShowTextHandle()

 }

ThfundFundList.prototype.getGroupConfApi = function(success){
  var t = this;
  jQuery.ajax({
    url:'/thfund/fund_group_conf/api',
    type:'GET',
    success:function(data){
      if (data.retCode == 0) {
        success(data.fundGroupInfo);
      }else{
      }
    }
  })
}

ThfundFundList.prototype.frontGroupHtmlUpdate = function(data, hasHotFund, all){
  var t = this;
  var thfundGroupHtml = '';
  var groupItemCount = data.length;
  if (hasHotFund) {
    groupItemCount++;
  }

  if (all) {
    groupItemCount++;
  }

  var width = t.wrapperWidth / groupItemCount;

  if (hasHotFund) {
    thfundGroupHtml += '<div style="width:'+width+'px;" class="thfund-fund-list-group-item">热销基金</div>';
  }
  if (all) {
    thfundGroupHtml += '<div style="width:'+width+'px;" class="thfund-fund-list-group-item">全部基金</div>';
  }

  thfundGroupHtml += t.getGroupHtml(data, width);
  jQuery('.thfund-fund-list-group').html(thfundGroupHtml).find('.thfund-fund-list-group-item').eq(0).addClass('selected');
}

ThfundFundList.prototype.getGroupHtml = function(data, width){
  var thfundGroupHtml = '';
  for(var i = 0; i < data.length; i++){
    thfundGroupHtml += '<div style="width:'+width+'px;" class="thfund-fund-list-group-item" fund_group_tid="'+data[i].fund_group_tid+'">'+data[i].fund_group_name+'</div>';
  }
  return thfundGroupHtml;
}

ThfundFundList.prototype.fundTypeHtmlUpdate = function(data, fund_group_tid){
  var t = this;
  var thfundTypeHtml = '';
  if (data && data.length > 1) {
    thfundTypeHtml += '<div class="thfund-fund-list-fundtype-item selected" fund_group_tid="'+fund_group_tid+'" fund_type_tid="0">全部</div>';
    for(var i = 0; i < data.length; i++){
      thfundTypeHtml += '<div class="thfund-fund-list-fundtype-item" fund_group_tid="'+fund_group_tid+'" fund_type_tid="'+data[i].tid+'">'+data[i].name+'</div>';
    }
    if (t.fixedFundTypePosition) {
      jQuery('.thfund-fund-list-fundtype').css('margin-bottom', t.fixedFundTypePositionMarginBottom);
    }
  }else{
    if (t.fixedFundTypePosition) {
      jQuery('.thfund-fund-list-fundtype').css('margin-bottom', '0');
    }

  }
  jQuery('.thfund-fund-list-fundtype').html(thfundTypeHtml);
    
}

ThfundFundList.prototype.getFundTypeByGid = function(group_conf, tid){
  for (var i = 0; i < group_conf.length; i++) {
    if (group_conf[i].fund_group_tid == tid) {
      return group_conf[i].fund_type;
    }
  }
  return false;
}

ThfundFundList.prototype.listenFundGroupClick = function(){
  var t = this;
  jQuery('.thfund-fund-list-group').on('click', '.thfund-fund-list-group-item', function(){
    jQuery(this).siblings().removeClass('selected');
    jQuery(this).addClass('selected');
    t.sortStatusReset();
    var fund_group_tid = jQuery(this).attr('fund_group_tid');
    if (fund_group_tid) {
      //基金分组
      var fundTypeData = t.getFundTypeByGid(t.thfundFundGroupInfo, fund_group_tid);
      t.fundTypeHtmlUpdate(fundTypeData, fund_group_tid);
      if (!fundTypeData.length) {
        //没有基金数据
        t.currentFundListData = [];
        t.listDataUpdate(t.currentFundListData);
      }else{
        //有基金数据
        if (t.fundListData[fund_group_tid]) {
          t.listDataUpdate(t.fundListData[fund_group_tid][0]);
        }else{
          t.getFundByGroupApi(fund_group_tid, 0, function(fundDatas){
            t.fundListData[fund_group_tid] = {};
            t.fundListData[fund_group_tid]['0'] = fundDatas;
            t.listDataUpdate(fundDatas);
          })
        }
      }
    }else if(t.fundListData.hot){
      //热销基金
      t.fundTypeHtmlUpdate(false);
      t.listDataUpdate(t.fundListData.hot)
    }else if(t.fundListData[0] && t.fundListData[0][0]){
      t.fundTypeHtmlUpdate(false);
      t.listDataUpdate(t.fundListData[0][0])
    }else{
      t.fundTypeHtmlUpdate(false);
      t.listDataUpdate([]);
    }
  });
}

ThfundFundList.prototype.listenFundTypeClick = function(){
  var t = this;
  jQuery('.thfund-fund-list-fundtype').on('click', '.thfund-fund-list-fundtype-item', function(){
    jQuery(this).siblings().removeClass('selected');
    jQuery(this).addClass('selected');
    t.sortStatusReset();
    var fund_group_tid = jQuery(this).attr('fund_group_tid');
    var fund_type_tid = jQuery(this).attr('fund_type_tid');
    if (t.fundListData[fund_group_tid] && t.fundListData[fund_group_tid][fund_type_tid]) {
      t.listDataUpdate(t.fundListData[fund_group_tid][fund_type_tid]);
    }else{
      t.getFundByGroupApi(fund_group_tid, fund_type_tid, function(fundDatas){
        t.fundListData[fund_group_tid][fund_type_tid] = fundDatas;
        t.listDataUpdate(fundDatas);
      })
    }
  });
}

ThfundFundList.prototype.listenSortClick = function(){
  var t = this;
  jQuery('.thfund-fund-list-sort').on('click', function(){
    var sortField = jQuery(this).attr('thfundSortField');
    t.sortStatusUpdate(sortField, jQuery(this));
    t.sortData();
  });
}

ThfundFundList.prototype.sortData = function(){
  var t = this;
  t.currentFundListData.sort(function(v1, v2){
    if (t.sortord == 'asc') {
      return (v1[t.sortField] != null ? v1[t.sortField].replace('%', '').replace(t.nullShowText, t.nullShowTextSortNum) : v1[t.sortField]) - (v2[t.sortField] != null ? v2[t.sortField].replace('%', '').replace(t.nullShowText, t.nullShowTextSortNum) : v2[t.sortField]);
    } else {
      return (v2[t.sortField] != null ? v2[t.sortField].replace('%', '').replace(t.nullShowText, t.nullShowTextSortNum) : v2[t.sortField]) - (v1[t.sortField] != null ? v1[t.sortField].replace('%', '').replace(t.nullShowText, t.nullShowTextSortNum) : v1[t.sortField]);
    }
  })
  t.listDataUpdate(t.currentFundListData)
}

ThfundFundList.prototype.sortStatusReset = function(){
  var t = this
  jQuery('.thfund-fund-list-sort img').attr('src', t.sortIconSrc);
  t.sortField = '';
  t.sortord = '';
}

ThfundFundList.prototype.sortStatusUpdate = function(sortField, element){
  var t = this;
  if (!t.sortField) {
    // 首次排序
    element.find('img').attr('src', t.sortUpIconSrc);
    t.sortField = sortField;
    t.sortord = 'asc';
  }else{
    if (sortField == t.sortField) {
      if (t.sortord == 'asc') {
        element.find('img').attr('src', t.sortDownIconSrc);
        t.sortord = 'desc';
      }else{
        element.find('img').attr('src', t.sortUpIconSrc);
        t.sortord = 'asc';
      }
      //未切换字段排序
    }else{
      //切换了字段排序
      element.siblings().find('img').attr('src', t.sortIconSrc);
      element.find('img').attr('src', t.sortUpIconSrc)
      t.sortField = sortField;
      t.sortord = 'asc';
    }
  }
}


ThfundFundList.prototype.getBaseHtml = function(){
  var t = this;
  var html = '<div class="thfund-fund-list-wrapper">\
                '+(t.searchBtn ? '\
                <div class="thfund-fund-list-search">\
                  <div class="thfund-fund-list-search-wrapper">\
                    <input type="text" class="thfund-fund-list-search-input" placeholder="基金代码 / 名称" />\
                    <img class="thfund-fund-list-search-icon" src="/sites/all/themes/thfund/images/search@2x.png" />\
                  </div>\
                </div>\
                ' : '')
                +'\
                <div class="thfund-fund-list-group">\
                </div>\
                <div class="thfund-fund-list-fundtype">\
                </div>\
                <div class="thfund-fund-list-table">\
                  <div class="thfund-fund-list-thead-table">\
                    <table>\
                      <thead>\
                        <tr>\
                          '+(t.theadTrCallback ? t[t.theadTrCallback]() : '\
                          <th style="width: '+t.tableColWidth.fundName+';">基金名称</th>\
                          <th style="width: '+t.tableColWidth.fundCode+';">基金代码</th>\
                          <th style="width: '+t.tableColWidth.netValue+';" class="thfund-fund-list-sort" thfundSortField="netValue">单位净值<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.totalNetValue+';" class="thfund-fund-list-sort" thfundSortField="totalNetValue">累计净值<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.dayInc+';" class="thfund-fund-list-sort" thfundSortField="dayInc">日涨幅<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.yearInc+';" class="thfund-fund-list-sort" thfundSortField="yearInc">近一年<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.setupInc+';" class="thfund-fund-list-sort" thfundSortField="setupInc">成立以来<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.incomeRatio+';" class="thfund-fund-list-sort" thfundSortField="incomeRatio">七日年化收益率<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.incomeUnit+';" class="thfund-fund-list-sort" thfundSortField="incomeUnit">万份收益<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.transactionDate+';">净值日期</th>\
                          <th style="width: '+t.tableColWidth.handle+';"></th>\
                          ')+'\
                        </tr>\
                      </thead>\
                    </table>\
                  </div>\
                  <div class="thfund-fund-list-tbody-table" style="height:'+t.tbodyTableHeight+'px;">\
                    <table>\
                      <tbody>\
                      </tbody>\
                    </table>\
                  </div>\
                </div>\
                '+(t.allFundBtn ? '\
                <div class="thfund-fund-list-goto-btn thfund-font-family-bold">\
                  <a href="/fundlist">全部基金</a>\
                </div>' : '')
                +'\
              </div>';
  return html;
}

ThfundFundList.prototype.fundlistGroupHtmlUpdate = function(data){
  var t = this;
  var thfundGroupHtml = '';
  var width = t.wrapperWidth / (data.length + 1);
  thfundGroupHtml += '<div style="width:'+width+'px;" class="thfund-fund-list-group-item">全部基金</div>';
  thfundGroupHtml += t.getGroupHtml(data, width);
  jQuery('.thfund-fund-list-group').html(thfundGroupHtml).find('.thfund-fund-list-group-item').eq(0).addClass('selected');
}

ThfundFundList.prototype.listenSearchClick = function(element) {
  var t = this;
  jQuery('.thfund-fund-list-search-icon').on('click', function(){
    jQuery(this).parents('.thfund-fund-list-wrapper').find('.thfund-fund-list-group-item').removeClass('selected').eq(0).addClass('selected');
    jQuery(this).parents('.thfund-fund-list-wrapper').find('.thfund-fund-list-fundtype-item').removeClass('selected').eq(0).addClass('selected');
    t.sortStatusReset();
    var searchText = jQuery(this).siblings('.thfund-fund-list-search-input').val().trim();
    if (searchText != '') {
      var searchResult = t.fundListData[t.thfundColumnGroupTid][0].filter(function(v, i){
        return (v.fundName.indexOf(searchText) != -1) || (v.fundCode.indexOf(searchText) != -1);
      });
      t.listDataUpdate(searchResult)
    }else{
      t.listDataUpdate(t.fundListData[t.thfundColumnGroupTid][0])
    }
  })
}
ThfundFundList.prototype.listenSearchEnter = function() {
  var t = this;
  var element = t.element;
  element.find('.thfund-fund-list-search-input').bind('keydown',function(event){
    if(event.keyCode == "13") {
       element.find('.thfund-fund-list-search-icon').click();
    }
});  
}

ThfundFundList.prototype.filterFundTypeHtmlUpdate = function(data, fund_group_tid) {
  var t = this;

  var html = ''

  if (data.length > 1) {
    html += '<div class="thfund-fund-list-filter-item selected">全部</div>'
    for (var i = 0; i < data.length; i++) {
      html += '<div class="thfund-fund-list-filter-item" fund_group_tid="' + fund_group_tid + '" fund_type_tid="' + data[i].tid + '">' + data[i].name + '</div>';
    }
  }


  t.element.find('.thfund-fund-list-filter-fund-type .thfund-fund-list-filter-sub-options').html(html)

}
ThfundFundList.prototype.getFilterHtml = function(fundGroupInfo) {
  var fundGroupHtml = ''

  for (var i = 0; i < fundGroupInfo.length; i++) {
    fundGroupHtml += '<div class="thfund-fund-list-filter-item" fund_group_tid="' + fundGroupInfo[i].fund_group_tid + '">' + fundGroupInfo[i].fund_group_name + '</div>';
  }


  var html = '\
    <div class="thfund-fund-list-filter">\
      <div class="thfund-fund-list-filter-fund-manager">\
        <div class="thfund-fund-list-filter-label">基金经理</div>\
        <div class="thfund-fund-list-filter-options">\
          <div class="thfund-fund-list-filter-item">全部</div>\
          <div class="thfund-fund-list-filter-item">首字母A-F</div>\
          <div class="thfund-fund-list-filter-item">首字母G-J</div>\
          <div class="thfund-fund-list-filter-item">首字母K-N</div>\
          <div class="thfund-fund-list-filter-item">首字母O-W</div>\
          <div class="thfund-fund-list-filter-item">首字母X-Y</div>\
          <div class="thfund-fund-list-filter-item">首字母Z</div>\
        </div>\
      </div>\
      <div class="thfund-fund-list-filter-fund-type">\
        <div class="thfund-fund-list-filter-label">基金类型</div>\
        <div class="thfund-fund-list-filter-options">\
          <div class="thfund-fund-list-filter-item">全部</div>\
          ' + fundGroupHtml + '\
        </div>\
        <div class="thfund-fund-list-filter-sub-options">\
        </div>\
      </div>\
      <div class="thfund-fund-list-filter-trading-status" style="display: none;">\
        <div class="thfund-fund-list-filter-label">基金交易状态</div>\
        <div class="thfund-fund-list-filter-options">\
          <div class="thfund-fund-list-filter-item">全部</div>\
          <div class="thfund-fund-list-filter-item">认购期</div>\
          <div class="thfund-fund-list-filter-item">开放</div>\
          <div class="thfund-fund-list-filter-item">直销可交易</div>\
          <div class="thfund-fund-list-filter-item">封闭期</div>\
        </div>\
      </div>\
      <div class="thfund-fund-list-filter-setup-year" style="display: none;">\
        <div class="thfund-fund-list-filter-label">基金成立年限</div>\
        <div class="thfund-fund-list-filter-options">\
          <div class="thfund-fund-list-filter-item">全部</div>\
          <div class="thfund-fund-list-filter-item">新基金</div>\
          <div class="thfund-fund-list-filter-item">1年以内</div>\
          <div class="thfund-fund-list-filter-item">1-2年</div>\
          <div class="thfund-fund-list-filter-item">2-3年</div>\
          <div class="thfund-fund-list-filter-item">3-5年</div>\
          <div class="thfund-fund-list-filter-item">6年以上</div>\
        </div>\
      </div>\
      <div class="thfund-fund-list-filter-risk-grade" style="display: none;">\
        <div class="thfund-fund-list-filter-label">风险等级</div>\
        <div class="thfund-fund-list-filter-options">\
          <div class="thfund-fund-list-filter-item">全部</div>\
          <div class="thfund-fund-list-filter-item" risk_level_id="26">低风险[R1]</div>\
          <div class="thfund-fund-list-filter-item" risk_level_id="93">中低风险[R2]</div>\
          <div class="thfund-fund-list-filter-item" risk_level_id="27">中风险[R3]</div>\
          <div class="thfund-fund-list-filter-item" risk_level_id="94">中高风险[R4]</div>\
          <div class="thfund-fund-list-filter-item" risk_level_id="28">高风险[R5]</div>\
        </div>\
      </div>\
      <div class="thfund-fund-list-filter-fund-scale" style="display: none;">\
        <div class="thfund-fund-list-filter-label">基金规模</div>\
        <div class="thfund-fund-list-filter-options">\
          <div class="thfund-fund-list-filter-item">全部</div>\
          <div class="thfund-fund-list-filter-item">5亿元以下</div>\
          <div class="thfund-fund-list-filter-item">5-10亿元</div>\
          <div class="thfund-fund-list-filter-item">10-30亿元</div>\
          <div class="thfund-fund-list-filter-item">30-100亿元</div>\
          <div class="thfund-fund-list-filter-item">100亿元以上</div>\
        </div>\
      </div>\
      <div class="thfund-fund-list-filter-advanced">\
        <div class="thfund-fund-list-filter-advanced-btn">高级筛选</div>\
      </div>\
    </div>';

  return html;
}

ThfundFundList.prototype.listenFilterClick = function() {
  var t = this;
  t.element.find('.thfund-fund-list-filter-advanced-btn').on('click', function () {
    t.element.find('.thfund-fund-list-filter-trading-status, .thfund-fund-list-filter-setup-year, .thfund-fund-list-filter-risk-grade, .thfund-fund-list-filter-fund-scale').toggle();
    jQuery(this).toggleClass('expanded')
  })

  t.element.find('.thfund-fund-list-filter').on('click', '.thfund-fund-list-filter-item', function () {
    jQuery(this).siblings().removeClass('selected');
    jQuery(this).addClass('selected');
    t.sortStatusReset();
    if (jQuery(this).parents('.thfund-fund-list-filter-fund-type .thfund-fund-list-filter-options').length > 0) {
      var fund_group_tid = jQuery(this).attr('fund_group_tid');
      var fundTypeData = t.getFundTypeByGid(t.thfundFundGroupInfo, fund_group_tid);
      t.filterFundTypeHtmlUpdate(fundTypeData, fund_group_tid);
    }
    t.filterSubmit();
  })
}

ThfundFundList.prototype.filterFundManager = function(data) {
  var t = this;
  var fundManager = t.element.find('.thfund-fund-list-filter-fund-manager .thfund-fund-list-filter-item.selected').index()


  var fundManagerFirstLetter = []
  jQuery.each(data.fundManager, function(index, value) {
    jQuery.each(pinyinUtil.getFirstLetter(value.substring(0, 1), true), function(i, v) {
      if (jQuery.inArray(v, fundManagerFirstLetter) === -1) {
        fundManagerFirstLetter.push(v);
      }
    });
  });

  var letters = [
    ['A', 'B', 'C', 'D', 'E', 'F'],
    ['G', 'H', 'I', 'J'],
    ['K', 'L', 'M', 'N'],
    ['O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W'],
    ['X', 'Y'],
    ['Z'],
  ]

  if (fundManager === 0) {
    return true
  }

  for (var i = 0; i < fundManagerFirstLetter.length; i++) {
    if (jQuery.inArray(fundManagerFirstLetter[i], letters[fundManager - 1]) !== -1) {
      return true;
    }
  }

  return false;

}

ThfundFundList.prototype.filterFundGroup = function(data) {
  var t = this;
  var fund_group_tid = t.element.find('.thfund-fund-list-filter-fund-type .thfund-fund-list-filter-options .thfund-fund-list-filter-item.selected').attr('fund_group_tid')
  if (fund_group_tid) {
    return fund_group_tid === data.fundGroupTid
  }
  return true;
}

ThfundFundList.prototype.filterFundType = function(data) {
  var t = this;
  var fund_type_tid = t.element.find('.thfund-fund-list-filter-fund-type .thfund-fund-list-filter-sub-options .thfund-fund-list-filter-item.selected').attr('fund_type_tid')
  if (fund_type_tid) {
    return fund_type_tid === data.fundCategoryId
  }
  return true;
}

ThfundFundList.prototype.filterTradingStatus = function(data) {
  var t = this;
  var tradingStatus = t.element.find('.thfund-fund-list-filter-trading-status .thfund-fund-list-filter-item.selected').index()
  switch (tradingStatus) {
    case 0:
      return true;
    case 1:
      return data.fundStatus === '认购期';
    case 2:
      return data.fundStatus === '正常开放';
    case 3:
      return data.appPurchaseStatus === '1';
    case 4:
      return data.fundStatus === '暂停交易';
    default:
      return false;
  }
}

ThfundFundList.prototype.filterSetupYear = function(data) {
  var t = this;
  var setupYear = t.element.find('.thfund-fund-list-filter-setup-year .thfund-fund-list-filter-item.selected').index()
  if (data.setupDate) {
    var setupDate = new Date(data.setupDate.substring(0,4)+'/'+data.setupDate.substring(4,6)+'/'+data.setupDate.substring(6,8))
    var diff = (new Date()).getTime() - setupDate.getTime()
  }
  var oneYear = 1000 * 60 * 60 * 24 * 365
  switch (setupYear) {
    case 0:
      return true;
    case 1:
      return data.fundIsNew;
    case 2:
      return diff !== undefined && diff >= 0 && diff < oneYear
    case 3:
      return diff !== undefined && diff >= oneYear && diff <= oneYear*2
    case 4:
      return diff !== undefined && diff >= oneYear*2 && diff <= oneYear*3
    case 5:
      return diff !== undefined && diff >= oneYear*3 && diff <= oneYear*5
    case 6:
      return diff !== undefined && diff > oneYear*6
    default:
      return false;
  }
}

ThfundFundList.prototype.filterRiskGrade = function(data) {
  var t = this;
  var riskLevelId = t.element.find('.thfund-fund-list-filter-risk-grade .thfund-fund-list-filter-item.selected').attr('risk_level_id')

  if (riskLevelId) {
    return data.riskLevelId === riskLevelId
  }

  return true
}

ThfundFundList.prototype.filterFundScale = function(data) {
  var t = this;
  var fundScale = t.element.find('.thfund-fund-list-filter-fund-scale .thfund-fund-list-filter-item.selected').index()
  switch (fundScale) {
    case 0:
      return true;
    case 1:
      return data.fundScale && data.fundScale < 500000000;
    case 2:
      return data.fundScale && data.fundScale >= 500000000 && data.fundScale < 1000000000;
    case 3:
      return data.fundScale && data.fundScale >= 1000000000 && data.fundScale < 3000000000;
    case 4:
      return data.fundScale && data.fundScale >= 3000000000 && data.fundScale < 10000000000;
    case 5:
      return data.fundScale && data.fundScale > 10000000000;
    default:
      return false;
  }
}

ThfundFundList.prototype.filterSubmit = function() {
  var t = this;
  var res = t.fundListData[t.thfundColumnGroupTid][0];

  res = res.filter(function (v, i) {
    return t.filterFundManager(v)
      && t.filterFundGroup(v)
      && t.filterFundType(v)
      && t.filterTradingStatus(v)
      && t.filterSetupYear(v)
      && t.filterRiskGrade(v)
      && t.filterFundScale(v)
  })

  t.listDataUpdate(res)
}

ThfundFundList.prototype.fundlistFilterHtmlUpdate = function(fundGroupInfo) {
  var t = this;
  t.element.find('.thfund-fund-list-search').after(t.getFilterHtml(fundGroupInfo));
  t.filterHtmlSelectReset()
}

ThfundFundList.prototype.filterHtmlSelectReset = function() {
  var t = this;
  t.element.find('.thfund-fund-list-filter-fund-manager .thfund-fund-list-filter-item').eq(0).addClass('selected')
  t.element.find('.thfund-fund-list-filter-fund-type .thfund-fund-list-filter-options .thfund-fund-list-filter-item').eq(0).addClass('selected')
  // t.element.find('.thfund-fund-list-filter-fund-type .thfund-fund-list-filter-sub-options .thfund-fund-list-filter-item').eq(0).addClass('selected')
  t.element.find('.thfund-fund-list-filter-trading-status .thfund-fund-list-filter-item').eq(0).addClass('selected')
  t.element.find('.thfund-fund-list-filter-setup-year .thfund-fund-list-filter-item').eq(0).addClass('selected')
  t.element.find('.thfund-fund-list-filter-risk-grade .thfund-fund-list-filter-item').eq(0).addClass('selected')
  t.element.find('.thfund-fund-list-filter-fund-scale .thfund-fund-list-filter-item').eq(0).addClass('selected')
}

ThfundFundList.prototype.fundlistBaseHtmlUpdate = function() {
  var t = this;
  t.element.find('.thfund-fund-list-table').css('border-top', '1px solid #CACACA');
  t.element.find('.thfund-fund-list-search-input').attr('placeholder', '请输入基金代码/名称/基金经理').css('width', '220px');
  t.element.find('.thfund-fund-list-wrapper').prepend('<div style="font-size: 26px;font-weight: bold;line-height: normal;color: #151515;">基金筛选</div>');
}

ThfundFundList.prototype.listenFundlistSearchClick = function() {
  var t = this;
  jQuery('.thfund-fund-list-search-icon').on('click', function(){
    jQuery(this).parents('.thfund-fund-list-wrapper').find('.thfund-fund-list-filter-item').removeClass('selected');

    t.filterFundTypeHtmlUpdate([])

    t.filterHtmlSelectReset()

    t.sortStatusReset();
    
    var searchText = jQuery(this).siblings('.thfund-fund-list-search-input').val().trim();
    if (searchText != '') {
      var searchResult = t.fundListData[t.thfundColumnGroupTid][0].filter(function(v, i){
        var fundManager = false
        jQuery.each(v.fundManager, function(index, value){
          if (value.indexOf(searchText) != -1) {
            fundManager = true
          }
        })
        return (v.fundName.indexOf(searchText) != -1) || (v.fundCode.indexOf(searchText) != -1) || fundManager;
      });
      t.listDataUpdate(searchResult)
    }else{
      t.listDataUpdate(t.fundListData[t.thfundColumnGroupTid][0])
    }
  })
}

ThfundFundList.prototype.fundlistInit = function(element) {
  var t = this;
  t.allFundBtn = false;
  t.tbodyTableHeight = 649;
  element.html(t.getBaseHtml());
  t.element = element;
  t.showCount = 12;
  t.fixedFundTypePosition = true;
  t.updateHtmlAfterHandle = 'incomeRatioAndincomeUnitShowStatus'
  t.fundlistBaseHtmlUpdate()
  t.getGroupConfApi(function(fundGroupInfo){
    // t.fundlistGroupHtmlUpdate(fundGroupInfo)
    t.fundlistFilterHtmlUpdate(fundGroupInfo)
    t.thfundFundGroupInfo = fundGroupInfo
    
    //请求全部分组
    if (fundGroupInfo.length) {
      t.getFundByGroupApi(0, 0, function(fundDatas){
        t.fundListData[0] = {};
        t.fundListData[0][0] = fundDatas;
        t.listDataUpdate(fundDatas);
        // t.fixedTbodyTableHeight(element, 12);
      })
    }
    
    // t.listenFundGroupClick();
    t.listenFilterClick();
    // t.listenFundTypeClick();
    t.listenSortClick();
    // t.listenSearchClick();
    t.listenFundlistSearchClick();
    t.listenSearchEnter();
  });
}

// ThfundFundList.prototype.fixedTbodyTableHeight = function(element, showCount){
ThfundFundList.prototype.fixedTbodyTableHeight = function(){
  var t = this;
  var element = t.element;
  var showCount = t.showCount;
  var tbodyTableHeight = 0;
  element.find('.thfund-fund-list-tbody-table tr').each(function(){
    if (jQuery(this).index() < showCount) {
      tbodyTableHeight += jQuery(this).height();
    }
  })
  element.find('.thfund-fund-list-tbody-table').height(tbodyTableHeight);
}

ThfundFundList.prototype.columnTableTitleSuffixHandle = function(name){
  var columnTableTitleSuffix = '类';
  var arr = name.split('');
  var length = arr.length;
  if (arr[length - 1] !== columnTableTitleSuffix) {
    arr.push(columnTableTitleSuffix)
  }
  return arr.join('');
}

ThfundFundList.prototype.getColumPageBaseHtml = function(){
  var t = this;
  var html = '<div class="thfund-fund-list-wrapper">\
                '+(t.searchBtn ? '\
                <div class="thfund-fund-list-search">\
                  <div class="thfund-fund-list-column-title thfund-font-family-bold">'+t.columnTableTitleSuffixHandle(t.thfundColumnGroupName)+'</div>\
                  <div class="thfund-fund-list-search-wrapper">\
                    <input type="text" class="thfund-fund-list-search-input" placeholder="基金代码 / 名称" />\
                    <img class="thfund-fund-list-search-icon" src="/sites/all/themes/thfund/images/search@2x.png" />\
                  </div>\
                </div>\
                ' : '')
                +'\
                <div class="thfund-fund-list-fundtype">\
                </div>\
                <div class="thfund-fund-list-table">\
                  <div class="thfund-fund-list-thead-table">\
                    <table>\
                      <thead>\
                        <tr>\
                          <th style="width: '+t.tableColWidth.fundName+';">基金名称</th>\
                          <th style="width: '+t.tableColWidth.fundCode+';">基金代码</th>\
                          '+(t.isColumnCurrency ? '\
                          <th style="width: '+t.tableColWidth.incomeRatio+';" class="thfund-fund-list-sort" thfundSortField="incomeRatio">七日年化收益率<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.incomeUnit+';" class="thfund-fund-list-sort" thfundSortField="incomeUnit">万份收益率<img src="'+t.sortIconSrc+'"></th>\
                          ' : '\
                          <th style="width: '+t.tableColWidth.netValue+';" class="thfund-fund-list-sort" thfundSortField="netValue">最新净值<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.dayInc+';" class="thfund-fund-list-sort" thfundSortField="dayInc">日涨幅<img src="'+t.sortIconSrc+'"></th>\
                          ')+'\
                          <th style="width: '+t.tableColWidth.monthInc+';" class="thfund-fund-list-sort" thfundSortField="monthInc">月涨幅<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.seasonInc+';" class="thfund-fund-list-sort" thfundSortField="seasonInc">季度涨幅<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.halfInc+';" class="thfund-fund-list-sort" thfundSortField="halfInc">半年涨幅<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.yearInc+';" class="thfund-fund-list-sort" thfundSortField="yearInc">近一年<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.setupInc+';" class="thfund-fund-list-sort" thfundSortField="setupInc">成立以来<img src="'+t.sortIconSrc+'"></th>\
                          <th style="width: '+t.tableColWidth.transactionDate+';">净值日期</th>\
                          <th style="width: '+t.tableColWidth.handle+';"></th>\
                        </tr>\
                      </thead>\
                    </table>\
                  </div>\
                  <div class="thfund-fund-list-tbody-table" style="height:'+t.tbodyTableHeight+'px;">\
                    <table>\
                      <tbody>\
                      </tbody>\
                    </table>\
                  </div>\
                </div>\
              </div>';
  return html;
}

ThfundFundList.prototype.getcolumnTableTr = function(data, newFundTagHtml, fundTagsHtml, fundBtnHtml, incomeUnitTipsHtml, incomeUnitTipsClass) {
  var t = this;
  return '<tr>\
            <td style="width: '+t.tableColWidth.fundName+';" class="'+((newFundTagHtml || fundTagsHtml) ? 'thfund-fund-list-tag-td' : '')+'">\
              <div class="thfund-fund-list-fund-name"><a href="/fundinfo/'+data.fundCode+'" title="'+data.fundName+'">'+data.fundName+'</a></div>\
              <div class="thfund-fund-list-tag">'+newFundTagHtml+fundTagsHtml+'</div>\
            </td>\
            <td style="width: '+t.tableColWidth.fundCode+';" class="thfund-fund-list-fund-code"><a href="/fundinfo/'+data.fundCode+'">'+data.fundCode+'</a></td>\
            '+(t.isColumnCurrency ? '\
            <td style="width: '+t.tableColWidth.incomeRatio+';" class="'+data.incomeRatioClass+'">'+data.incomeRatio+'</td>\
            <td style="width: '+t.tableColWidth.incomeUnit+';" class="'+data.incomeUnitClass+'">'+data.incomeUnit+'</td>\
            ' : '\
            <td style="width: '+t.tableColWidth.netValue+';">'+data.netValue+'</td>\
            <td style="width: '+t.tableColWidth.dayInc+';" class="'+data.oneDayClass+'">'+data.dayInc+'</td>\
            ')+'\
            <td style="width: '+t.tableColWidth.monthInc+';" class="'+data.monthIncClass+'">'+data.monthInc+'</td>\
            <td style="width: '+t.tableColWidth.seasonInc+';" class="'+data.seasonIncClass+'">'+data.seasonInc+'</td>\
            <td style="width: '+t.tableColWidth.halfInc+';" class="'+data.halfIncClass+'">'+data.halfInc+'</td>\
            <td style="width: '+t.tableColWidth.yearInc+';" class="'+data.oneYearClass+'">'+data.yearInc+'</td>\
            <td style="width: '+t.tableColWidth.setupInc+';" class="'+data.setupIncClass+'">'+data.setupInc+'</td>\
            <td style="width: '+t.tableColWidth.transactionDate+';">'+t.formatTransactionDate(data.transactionDate)+'</td>\
            <td style="width: '+t.tableColWidth.handle+';">\
              '+fundBtnHtml+'\
            </td>\
          </tr>';

}

ThfundFundList.prototype.setColumnTableColWidth = function() {
  var t = this;
  t.tableColWidth.fundName = '160px';
  t.tableColWidth.fundCode = '100px';
  t.tableColWidth.netValue = '96px';
  t.tableColWidth.dayInc = '96px';
  t.tableColWidth.monthInc = '96px';
  t.tableColWidth.seasonInc = '96px';
  t.tableColWidth.halfInc = '96px';
  t.tableColWidth.yearInc = '96px';
  t.tableColWidth.setupInc = '96px';
  t.tableColWidth.transactionDate = '132px';
  t.tableColWidth.handle = '134px';
  if (t.isColumnCurrency) {
    t.tableColWidth.incomeRatio = '130px';
    t.tableColWidth.incomeUnit = '122px';
    t.tableColWidth.monthInc = '84px';
    t.tableColWidth.seasonInc = '84px';
    t.tableColWidth.halfInc = '84px';
    t.tableColWidth.yearInc = '84px';
    t.tableColWidth.setupInc = '84px';
  }
}

ThfundFundList.prototype.columnInit = function(tid, name, isColumnCurrency, element) {
  var t = this;
  t.thfundColumnGroupTid = tid;
  t.thfundColumnGroupName = name;
  t.tbodyTableHeight = 324;  
  t.isColumnCurrency = isColumnCurrency;
  t.setColumnTableColWidth();
  element.html(t.getColumPageBaseHtml());
  t.element = element;
  t.getGroupConfApi(function(fundGroupInfo){
    var fundTypeConf = t.getFundTypeByGid(fundGroupInfo, tid);
    t.fundTypeHtmlUpdate(fundTypeConf, tid)
    if (fundTypeConf && fundTypeConf.length > 1) {
      element.find('.thfund-fund-list-fundtype').prepend('<div class="thfund-fund-list-fund-type-label thfund-font-family-bold">基金类型</div>')
    }
    t.getFundByGroupApi(tid, 0, function(fundDatas){
      t.fundListData[0] = {};
      t.fundListData[tid] = {};
      t.fundListData[tid][0] = fundDatas;
      t.tbodyTrCallback = 'getcolumnTableTr';
      t.listDataUpdate(fundDatas)
      // t.fixedTbodyTableHeight(element, 6);
      t.listenFundTypeClick();
      t.listenSortClick();
      t.listenSearchClick();
      t.listenSearchEnter();
    })

  })
}

ThfundFundList.prototype.getOverseasAssetDeployTypeApi = function(success) {
  jQuery.ajax({
    url:'/thfund/overseasAssets/type/api',
    type:'get',
    success:function(data){
      if (data.retCode == 0) {
        success(data.typeInfos)
      }
    }
  });
}
ThfundFundList.prototype.getOverseasAssetDeployApi = function(success) {
  jQuery.ajax({
    url:'thfund/fundList/hotRecom/api/OverseasAssets',
    type:'get',
    success:function(data){
      if (data.retCode == 0) {
        success(data.fundListInfos)
      }
    }
  });
}

ThfundFundList.prototype.overseasAssetDeployTypeDataConvert = function(data) {
  var ret = [];
  for(var i = 0; i < data.length; i++){
    if (data[i].tid != 0) {
      ret.push({
        fund_group_tid:data[i].tid,
        fund_group_name:data[i].name,
        fund_type:[0],
      });
    }
  }
  return ret;
}


ThfundFundList.prototype.overseasAssetDeployDataHandle = function(type_conf, data) {
  var ret = {};
  ret[0] = {};
  ret[0][0] = data[0];
  for(var i = 0; i < type_conf.length; i++){
    ret[type_conf[i].fund_group_tid] = {}
    ret[type_conf[i].fund_group_tid][0] = data[type_conf[i].fund_group_tid]
  }
  return ret;
}

ThfundFundList.prototype.objIsEmpty = function(obj) {
  if (JSON.stringify(obj) == '{}') {
    return true;
  }
  return false;
}

ThfundFundList.prototype.overseasAssetDeployInit = function(element) {
  var t = this;
  t.allFundBtn = false;
  t.searchBtn = false;
  t.tbodyTableHeight = 324;  
  t.theadTrCallback = 'getTheadTrLayout3Html';
  t.tbodyTrCallback = 'getTbodyTrLayout3Html';
  t.tableColWidth.annualYeildFound = '139px';
  t.tableColWidth.monthInc = '135px';
  t.tableColWidth.seasonInc = '135px';
  t.tableColWidth.halfInc = '135px';
  t.tableColWidth.yearInc = '135px';
  t.tableColWidth['3yearInc'] = '135px';
  t.element = element;
  element.html('<div class="thfund-section-title">相关产品</div>' + t.getBaseHtml());
  t.getOverseasAssetDeployTypeApi(function(typeInfos){
    t.thfundFundGroupInfo = t.overseasAssetDeployTypeDataConvert(typeInfos)
    t.frontGroupHtmlUpdate(t.thfundFundGroupInfo)
    t.getOverseasAssetDeployApi(function(fundListInfos){
      t.fundListData = t.overseasAssetDeployDataHandle(t.thfundFundGroupInfo, fundListInfos)
      if (!t.objIsEmpty(t.fundListData)) {
        element.show();
      }
      t.listDataUpdate(fundListInfos[t.thfundFundGroupInfo[0].fund_group_tid])
      // t.fixedTbodyTableHeight(element, 6);
      t.listenFundGroupClick();
      t.listenSortClick();
    })
  })
}

ThfundFundList.prototype.getPensionFinanceFundApi = function(success) {
  reqUrl = "/thfund/fundList/hotRecom/api/PensionFinancing";
  jQuery.ajax({
    url: reqUrl,
    type: "get",
    success: function (data) {
      if (data.retCode == 0) {
        success(data.fundListInfos)
      }
    }
  });
}

ThfundFundList.prototype.pensionFinanceInit = function(element) {
  var t = this;
  t.allFundBtn = false;
  t.searchBtn = false;
  t.tbodyTableHeight = 'auto';
  t.theadTrCallback = 'getTheadTrLayout2Html';
  t.tbodyTrCallback = 'getTbodyTrLayout2Html';
  t.tableColWidth.netValue = '99px';
  t.tableColWidth.totalNetValue = '99px';
  t.tableColWidth.dayInc = '99px';
  t.tableColWidth.yearInc = '99px';
  t.tableColWidth['3yearInc'] = '99px';
  t.tableColWidth.thisYearInc = '99px';
  t.tableColWidth.setupInc = '102px';
  // t.tableColWidth['3yearInc'] = '144px';
  // t.tableColWidth.thisYearInc = '90px';
  t.element = element;
  element.append(t.getBaseHtml());
  element.find('.thfund-fund-list-tbody-table').css({'height':'auto', 'max-height':'324px'});
  t.getPensionFinanceFundApi(function(fundListInfos){
    t.listDataUpdate(fundListInfos)
    // t.fixedTbodyTableHeight(element, 6);
    t.listenSortClick();

  })

}

ThfundFundList.prototype.getTheadTrLayout2Html = function() {
  var t = this;
  return '\
    <th style="width: '+t.tableColWidth.fundName+';">基金名称</th>\
    <th style="width: '+t.tableColWidth.fundCode+';">基金代码</th>\
    <th style="width: '+t.tableColWidth.netValue+';" class="thfund-fund-list-sort" thfundSortField="netValue">单位净值<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.totalNetValue+';" class="thfund-fund-list-sort" thfundSortField="totalNetValue">累计净值<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.dayInc+';" class="thfund-fund-list-sort" thfundSortField="dayInc">日涨幅<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.yearInc+';" class="thfund-fund-list-sort" thfundSortField="yearInc">近一年<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth['3yearInc']+';" class="thfund-fund-list-sort" thfundSortField="3yearInc">近三年<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.thisYearInc+';" class="thfund-fund-list-sort" thfundSortField="thisYearInc">今年以来<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.setupInc+';" class="thfund-fund-list-sort" thfundSortField="setupInc">成立以来<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.transactionDate+';">净值日期</th>\
    <th style="width: '+t.tableColWidth.handle+';"></th>\
  ';
}

ThfundFundList.prototype.getTbodyTrLayout2Html = function(data, newFundTagHtml, fundTagsHtml, fundBtnHtml, incomeUnitTipsHtml, incomeUnitTipsClass) {
  var t = this;
  return '<tr>\
            <td style="width: '+t.tableColWidth.fundName+';" class="'+((newFundTagHtml || fundTagsHtml) ? 'thfund-fund-list-tag-td' : '')+'">\
              <div class="thfund-fund-list-fund-name" style="width:'+t.tableColWidth.fundName+';"><a href="/fundinfo/'+data.fundCode+'" title="'+data.fundName+'">'+data.fundName+'</a></div>\
              <div class="thfund-fund-list-tag">'+newFundTagHtml+fundTagsHtml+'</div>\
            </td>\
            <td style="width: '+t.tableColWidth.fundCode+';" class="thfund-fund-list-fund-code"><a href="/fundinfo/'+data.fundCode+'">'+data.fundCode+'</a></td>\
            <td style="width: '+t.tableColWidth.netValue+';">'+data.netValue+'</td>\
            <td style="width: '+t.tableColWidth.totalNetValue+';">'+data.totalNetValue+'</td>\
            <td style="width: '+t.tableColWidth.dayInc+';" class="'+data.oneDayClass+'">'+data.dayInc+'</td>\
            <td style="width: '+t.tableColWidth.yearInc+';" class="'+data.oneYearClass+'">'+data.yearInc+'</td>\
            <td style="width: '+t.tableColWidth['3yearInc']+';" class="'+data['3yearInc']+'">'+data['3yearInc']+'</td>\
            <td style="width: '+t.tableColWidth.thisYearInc+';" class="'+data.thisYearIncClass+'">'+data.thisYearInc+'</td>\
            <td style="width: '+t.tableColWidth.setupInc+';" class="'+data.setupIncClass+'">'+data.setupInc+'</td>\
            <td style="width: '+t.tableColWidth.transactionDate+';">'+t.formatTransactionDate(data.transactionDate)+'</td>\
            <td style="width: '+t.tableColWidth.handle+';">\
              '+fundBtnHtml+'\
            </td>\
          </tr>';

}

ThfundFundList.prototype.getTheadTrLayout3Html = function() {
  var t = this;
  return '\
    <th style="width: '+t.tableColWidth.fundName+';">基金名称</th>\
    <th style="width: '+t.tableColWidth.fundCode+';">基金代码</th>\
    <th style="width: '+t.tableColWidth.annualYeildFound+';" class="thfund-fund-list-sort" thfundSortField="annualYeildFound">历史年化<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.monthInc+';" class="thfund-fund-list-sort" thfundSortField="monthInc">近一月<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.seasonInc+';" class="thfund-fund-list-sort" thfundSortField="seasonInc">近三月<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.halfInc+';" class="thfund-fund-list-sort" thfundSortField="halfInc">近半年<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.yearInc+';" class="thfund-fund-list-sort" thfundSortField="yearInc">近一年<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth['3yearInc']+';" class="thfund-fund-list-sort" thfundSortField="3yearInc">近三年<img src="'+t.sortIconSrc+'"></th>\
    <th style="width: '+t.tableColWidth.handle+';"></th>\
  ';
}

ThfundFundList.prototype.getTbodyTrLayout3Html = function(data, newFundTagHtml, fundTagsHtml, fundBtnHtml, incomeUnitTipsHtml, incomeUnitTipsClass) {
  var t = this;
  return '<tr>\
            <td style="width: '+t.tableColWidth.fundName+';" class="'+((newFundTagHtml || fundTagsHtml) ? 'thfund-fund-list-tag-td' : '')+'">\
              <div class="thfund-fund-list-fund-name" style="width:'+t.tableColWidth.fundName+';"><a href="/fundinfo/'+data.fundCode+'" title="'+data.fundName+'">'+data.fundName+'</a></div>\
              <div class="thfund-fund-list-tag">'+newFundTagHtml+fundTagsHtml+'</div>\
            </td>\
            <td style="width: '+t.tableColWidth.fundCode+';" class="thfund-fund-list-fund-code"><a href="/fundinfo/'+data.fundCode+'">'+data.fundCode+'</a></td>\
            <td style="width: '+t.tableColWidth.annualYeildFound+';" class="'+data.annualYeildFoundClass+'">'+data.annualYeildFound+'</td>\
            <td style="width: '+t.tableColWidth.monthInc+';" class="'+data.monthIncClass+'">'+data.monthInc+'</td>\
            <td style="width: '+t.tableColWidth.seasonInc+';" class="'+data.seasonIncClass+'">'+data.seasonInc+'</td>\
            <td style="width: '+t.tableColWidth.halfInc+';" class="'+data.halfIncClass+'">'+data.halfInc+'</td>\
            <td style="width: '+t.tableColWidth.yearInc+';" class="'+data.yearIncClass+'">'+data.yearInc+'</td>\
            <td style="width: '+t.tableColWidth['3yearInc']+';" class="'+data['3yearInc']+'">'+data['3yearInc']+'</td>\
            <td style="width: '+t.tableColWidth.handle+';">\
              '+fundBtnHtml+'\
            </td>\
          </tr>';

}

ThfundFundList.prototype.allFundIsCurrency = function(data) {
  for(var i = 0; i < data.length; i++){
    if (!data[i].fundIsCurrency) {
      return false;
    }
  }
  return true;
}

ThfundFundList.prototype.incomeRatioAndincomeUnitShowStatus = function(data) {
  var t = this
  var allFundIsCurrency = t.allFundIsCurrency(data)
  var theadTrElement = t.element.find('.thfund-fund-list-thead-table').find('tr')
  var tbodyTrElement = t.element.find('.thfund-fund-list-tbody-table').find('tr')
  var groupId = t.element.find('.thfund-fund-list-filter-fund-type .thfund-fund-list-filter-options .thfund-fund-list-filter-item.selected').attr('fund_group_tid')
  if (!groupId) {
    groupId = t.element.find('.thfund-fund-list-group .selected').attr('fund_group_tid')
  }
  var isShow = groupId > 0 ? allFundIsCurrency : false 
  t.fixedHideIncomeRatioAndincomeUnitWidth(theadTrElement, isShow)
  t.fixedHideIncomeRatioAndincomeUnitWidth(tbodyTrElement, isShow)
}

ThfundFundList.prototype.fixedHideIncomeRatioAndincomeUnitWidth = function(element, isShow) {
  var t = this
  element.each(function(){
    var cell = jQuery(this).children()
    var i = 0
    cell.eq(i++).width(isShow ? t.tableColWidth.fundName : 180).find('.thfund-fund-list-fund-name').width(isShow ? t.tableColWidth.fundName : 180)
    cell.eq(i++).width(isShow ? t.tableColWidth.fundCode : 104)
    cell.eq(i++).width(isShow ? t.tableColWidth.netValue : 134)
    cell.eq(i++).width(isShow ? t.tableColWidth.totalNetValue : 130)
    cell.eq(i++).width(isShow ? t.tableColWidth.dayInc : 116)
    cell.eq(i++).width(isShow ? t.tableColWidth.yearInc : 150)
    cell.eq(i++).width(isShow ? t.tableColWidth.setupInc : 132)
    if (isShow) {
      cell.eq(i++).show()
      cell.eq(i++).show()
    }else{
      cell.eq(i++).hide()
      cell.eq(i++).hide()
    }
    cell.eq(i++).width(isShow ? t.tableColWidth.transactionDate : 121)
    cell.eq(i++).width(isShow ? t.tableColWidth.handle : 131)
  })
}

ThfundFundList.prototype.nullShowTextHandle = function(){
  var t = this
  var tbodyTrElement = t.element.find('.thfund-fund-list-tbody-table').find('td')
  tbodyTrElement.each(function(){
    if (jQuery(this).text() === t.nullShowText) {
      jQuery(this).addClass(t.nullShowTextClass)
    }
  })
}
