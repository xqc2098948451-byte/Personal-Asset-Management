/**
 * Created by E3 on 2018/10/9.
 */

$(function () {
  if ($(window).scrollTop() >= 55) {
    $('.nav').css({
      top: '0px',
      position: 'fixed',
    });
    $('.banner').css('marginTop', '96px');
  } else {
    $('.nav').css({
      top: '0px',
      position: 'relative',
    });
    $('.banner').css('marginTop', '0px');
  }

  if ($(window).scrollTop() >= 1100) {
    $('.global-toolbar').css('position', 'fixed');
  } else {
    $('.global-toolbar').css('position', 'absolute');
  }

  //检测屏幕滚动 检测侧边栏固定定位
  window.addEventListener('scroll', function (e) {
    //alert("滚动了");
    //变量t就是滚动条滚动时，到顶部的距离
    var t = document.documentElement.scrollTop || document.body.scrollTop;

    if (t >= 55) {
      $('.nav').css({
        top: '0px',
        position: 'fixed',
      });
      $('.banner').css('marginTop', '96px');
    } else {
      $('.nav').css({
        top: '0px',
        position: 'relative',
      });
      $('.banner').css('marginTop', '0px');
    }

    if (t >= 1100) {
      $('.global-toolbar').css('position', 'fixed');
    } else {
      $('.global-toolbar').css('position', 'absolute');
    }
  });

  $('.fundkind li').on('click', function () {
    var curIndex = $(this).index();

    $('.fund_content>li').eq(curIndex).show().siblings().hide();
    $(this).addClass('active').siblings().removeClass('active');
  });

  $('.pro_trend_date li').on('click', function () {
    $(this).addClass('active').siblings().removeClass('active');
  });

  var buyNum = 10.0;
  $('.buy_btn').on('click', function (e) {
    e.stopPropagation();
    $('.buy_input').show();
    $('.buy_input').focus();
    $('.buy_tips').hide();
  });

  $('.buy_input').on('click', function (e) {
    e.stopPropagation();
  });
  $('.buy_input').on('change', function (e) {
    e.stopPropagation();
    buyNum = $(this).val();
  });

  // $('body').on('click', function (e) {
  //     // e.preventDefault();
  //     $('.buy_tips').text('购买金额' + buyNum);
  //     $('.buy_input').hide();
  //     $('.buy_input').blur();
  //     $('.buy_tips').show();
  // });

  $('.world_limit>span').text(
    '本基金投资具有良好流动性的金融工具，投资范围包括国内依法发行上市的A股、国债、金融债、企业债、央行票据、可转换债券、权证及国家证券监管机构允许基金投资的其它金融工具。其中，股票投资的比例范围为基金资产的60%－95%；债券、权证、货币市场工具及国家证券监管机构允许基金投资的其他金融工具占基金资产的比例范围为5-40%。现金或者到期日在一年以内的政府债券占基金资产净值的比例不低于5%。本基金将不低于80%的股票资产投资于中小盘股票。 基金管理人每半年末将对中国A股市场中的股票按流通市值从小到大排序并相加，累计流通市值达到A股总流通市值70%的这部分股票归入中小盘股票。在此期间对于未被纳入最近一次排序范围的股票(如新股上市等)，如果其流通市值可满足以上标准，也称为中小盘股票。 一般情况下，上述所称的流通市值指的是在国内证券交易所上市交易的股票的流通股本乘以收盘价。如果排序时股票暂停'
  );

  $('.open_show').on('click', function () {
    $('.world_limit>span').text(
      '本基金投资具有良好流动性的金融工具，投资范围包括国内依法发行上市的A股、国债、金融债、企业债、央行票据、可转换债券、权证及国家证券监管机构允许基金投资的其它金融工具。其中，股票投资的比例范围为基金资产的60%－95%；债券、权证、货币市场工具及国家证券监管机构允许基金投资的其他金融工具占基金资产的比例范围为5-40%。现金或者到期日在一年以内的政府债券占基金资产净值的比例不低于5%。本基金将不低于80%的股票资产投资于中小盘股票。 基金管理人每半年末将对中国A股市场中的股票按流通市值从小到大排序并相加，累计流通市值达到A股总流通市值70%的这部分股票归入中小盘股票。在此期间对于未被纳入最近一次排序范围的股票(如新股上市等)，如果其流通市值可满足以上标准，也称为中小盘股票。 一般情况下，上述所称的流通市值指的是在国内证券交易所上市交易的股票的流通股本乘以收盘价。如果排序时股票暂停交易或停牌等原因造成计算修正的，本基金将根据市场情况，取停牌前收盘价或最能体现投资者利益最大化原则的公允价值计算流通市值。 如果今后市场中出现更科学合理的中小盘股票界定及流通市值计算方式，本基金将予以相应调整，并提前三个工作日公告变更后具体的计算方法。 此外，如法律法规或监管机构以后允许基金投资的其他品种，基金管理人在履行适当程序后,可以将其纳入投资范围；如法律法规或中国证监会变更投资品种的比例限制的，基金管理人可依据相关规定履行适当程序后相应调整本基金的投资比例上限规定，不需经基金份额持有人大会审议。 '
    );
    $('.close_hide').show();
    $(this).hide();
  });
  $('.close_hide').on('click', function () {
    $('.world_limit>span').text(
      '本基金投资具有良好流动性的金融工具，投资范围包括国内依法发行上市的A股、国债、金融债、企业债、央行票据、可转换债券、权证及国家证券监管机构允许基金投资的其它金融工具。其中，股票投资的比例范围为基金资产的60%－95%；债券、权证、货币市场工具及国家证券监管机构允许基金投资的其他金融工具占基金资产的比例范围为5-40%。现金或者到期日在一年以内的政府债券占基金资产净值的比例不低于5%。本基金将不低于80%的股票资产投资于中小盘股票。 基金管理人每半年末将对中国A股市场中的股票按流通市值从小到大排序并相加，累计流通市值达到A股总流通市值70%的这部分股票归入中小盘股票。在此期间对于未被纳入最近一次排序范围的股票(如新股上市等)，如果其流通市值可满足以上标准，也称为中小盘股票。 一般情况下，上述所称的流通市值指的是在国内证券交易所上市交易的股票的流通股本乘以收盘价。如果排序时股票暂停'
    );
    $('.open_show').show();
    $(this).hide();
  });

  //用户搜索栏搜索输入
  $('.login_search').on('input propertychange', function () {
    loginSearchVal = $(this).val();
    if (loginSearchVal == '摩根') {
      $('.search_list').fadeIn(300);
      $('.search_inner').show();
      $('.search_none').hide();
    } else if (loginSearchVal) {
      $('.search_list').fadeIn(300);
      $('.search_none').show();
      $('.search_inner').hide();
    } else {
      $('.search_list').fadeOut(300);
      $('.search_none').hide();
      $('.search_inner').hide();
    }
  });
  function getParam(paramName) {
    var reg = new RegExp('(^|&)' + paramName + '=([^&]*)(&|$)', 'i');
    var r = window.location.search.slice(1).match(reg);
    var search = window.location.hash.slice(1).split('?');
    var searchLength = search.length;
    if (searchLength > 1) {
      r = window.location.hash.slice(1).split('?')[1].match(reg);
    }
    if (r != null) {
      return decodeURI(r[2]);
    } else {
      return null;
    }
  }
  // 带有hideTrade=true的url 会隐藏购买btn
  var hideTrade = getParam('hideTrade') || sessionStorage.getItem('hideTrade');
  if (hideTrade) {
    var btnNode = $($('#goumai').children()[0]);
    var btnOriginClick = btnNode.attr('onclick');
    var btnOriginStyle = btnNode.attr('style') || '';
    if (hideTrade === 'true') {
      sessionStorage.setItem('hideTrade', true);
      btnNode.attr('onclick', 'javascript:void(0)');
      btnNode.attr(
        'style',
        'display: none'
        // 'background: #b4b4b4;text-shadow: none;cursor: default;'
      );
    } else {
      sessionStorage.setItem('hideTrade', false);
      btnNode.attr('onclick', btnOriginClick);
      btnNode.attr('style', btnOriginStyle);
    }
  }
});
